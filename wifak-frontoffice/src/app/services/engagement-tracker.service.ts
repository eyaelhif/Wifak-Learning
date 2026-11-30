import { Injectable, NgZone } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { API_BASE_URL } from './api.config';
import { AuthService } from './auth.service';

/** Un événement de navigation, tel qu'enregistré dans la table learning_events. */
export interface TrackEvent {
  type: string;
  courseId: number;
  slide?: number | null;
  ts: number;            // millisecondes depuis 1970 (heure du navigateur)
  sessionId: string;
  meta?: { [key: string]: unknown };
}

/**
 * Collecte des traces de navigation pour le module « engagement des apprenants ».
 *
 * Ce qui est enregistré (et rien d'autre) : ouverture du cours, changement de diapositive
 * (avec son nombre de mots), changement d'onglet, inactivité de plus de 60 s (ni souris, ni
 * clavier, ni défilement), réponses au quiz (juste / faux), sortie du cours.
 * Aucun contenu saisi, aucune caméra.
 *
 * Les événements sont gardés en mémoire et envoyés PAR LOTS toutes les 15 s ; à la fermeture
 * de l'onglet, le dernier lot part avec fetch(..., { keepalive: true }) (sendBeacon ne permet
 * pas d'envoyer le jeton JWT).
 *
 * Désactivation : localStorage « wifak-tracking-optout » = « 1 ».
 */
@Injectable({ providedIn: 'root' })
export class EngagementTrackerService {
  private readonly url = `${API_BASE_URL}/tracking/events`;
  private static readonly FLUSH_MS = 15000;
  private static readonly HEARTBEAT_MS = 60000;
  private static readonly IDLE_MS = 60000;
  private static readonly SESSION_GAP_MS = 30 * 60000;
  private static readonly MAX_QUEUE = 2000;

  private queue: TrackEvent[] = [];
  private courseId?: number;
  private totalSlides = 0;
  private sessionId = '';
  private lastEventAt = 0;
  private lastActivity = Date.now();
  private idle = false;
  private timers: ReturnType<typeof setInterval>[] = [];

  constructor(private http: HttpClient, private auth: AuthService, private zone: NgZone) {
    if (typeof document === 'undefined') { return; }
    // Écouteurs hors de la zone Angular : ils ne déclenchent pas de détection de changements.
    this.zone.runOutsideAngular(() => {
      document.addEventListener('visibilitychange', () => {
        if (!this.courseId) { return; }
        if (document.visibilityState === 'hidden') {
          this.push('tab_hidden');
          this.flush(true);
        } else {
          this.push('tab_visible');
          this.onActivity();
        }
      });
      ['mousemove', 'keydown', 'scroll', 'click', 'touchstart', 'wheel'].forEach((name) =>
        window.addEventListener(name, () => this.onActivity(), { passive: true, capture: true }));
      window.addEventListener('pagehide', () => {
        if (this.courseId) { this.push('course_leave'); }
        this.flush(true);
      });
    });
  }

  /** Ouverture d'un cours (appelé quand les diapositives sont prêtes). */
  startCourse(courseId: number, totalSlides: number): void {
    if (!this.enabled()) { return; }
    if (this.courseId && this.courseId !== courseId) { this.endCourse(); }
    this.courseId = courseId;
    this.totalSlides = totalSlides;
    this.newSession();
    this.startTimers();
  }

  /** Changement de diapositive. `words` sert à calculer le temps de lecture attendu. */
  slide(index: number, words: number, kind: string): void {
    this.push('slide_open', index, { words, kind });
  }

  /** Réponse à une question du quiz. */
  quizAnswer(slideIndex: number, question: number, correct: boolean): void {
    this.push('quiz_answer', slideIndex, { question, correct });
  }

  /** Début du quiz (l'apprenant a confirmé). */
  quizStart(slideIndex: number, questions: number): void {
    this.push('quiz_start', slideIndex, { questions });
  }

  /** Fin du quiz : raison (TERMINE, QUITTE, ONGLET) et résultat obtenu. */
  quizEnd(slideIndex: number, reason: string, answered: number, correct: number, total: number): void {
    this.push('quiz_end', slideIndex, { reason, answered, correct, total });
    this.flush(true);
  }

  /** Sortie du cours (destruction de la page). */
  endCourse(): void {
    if (!this.courseId) { return; }
    this.push('course_leave');
    this.flush(false);
    this.stopTimers();
    this.courseId = undefined;
  }

  // ── interne ────────────────────────────────────────────────────────────────
  private enabled(): boolean {
    try {
      return localStorage.getItem('wifak-tracking-optout') !== '1' && !!this.auth.getToken();
    } catch {
      return !!this.auth.getToken();
    }
  }

  private newSession(): void {
    const rand = Math.random().toString(36).slice(2, 10);
    this.sessionId = `${Date.now().toString(36)}-${rand}`;
    this.lastEventAt = Date.now();
    this.idle = false;
    this.lastActivity = Date.now();
    this.queue.push({ type: 'course_open', courseId: this.courseId!, slide: null, ts: Date.now(),
      sessionId: this.sessionId, meta: { total_slides: this.totalSlides } });
  }

  private push(type: string, slide: number | null = null, meta?: { [key: string]: unknown }, ts = Date.now()): void {
    if (!this.courseId || !this.sessionId) { return; }
    // Plus de 30 min sans rien (onglet oublié) : la visite suivante est une nouvelle séance.
    if (ts - this.lastEventAt > EngagementTrackerService.SESSION_GAP_MS && type !== 'course_leave') {
      this.newSession();
    }
    this.lastEventAt = ts;
    this.queue.push({ type, courseId: this.courseId, slide, ts, sessionId: this.sessionId, meta });
    if (this.queue.length > EngagementTrackerService.MAX_QUEUE) {
      this.queue.splice(0, this.queue.length - EngagementTrackerService.MAX_QUEUE);
    }
  }

  private onActivity(): void {
    const now = Date.now();
    this.lastActivity = now;
    if (this.idle && this.courseId) {
      this.idle = false;
      this.push('idle_end', null, undefined, now);
    }
  }

  private checkIdle(): void {
    if (!this.courseId || this.idle || document.visibilityState === 'hidden') { return; }
    if (Date.now() - this.lastActivity > EngagementTrackerService.IDLE_MS) {
      this.idle = true;
      // l'inactivité a commencé 60 s après la dernière action
      this.push('idle_start', null, undefined, this.lastActivity + EngagementTrackerService.IDLE_MS);
    }
  }

  private startTimers(): void {
    this.stopTimers();
    this.zone.runOutsideAngular(() => {
      this.timers.push(setInterval(() => this.flush(false), EngagementTrackerService.FLUSH_MS));
      this.timers.push(setInterval(() => this.checkIdle(), 5000));
      this.timers.push(setInterval(() => {
        if (this.courseId && document.visibilityState !== 'hidden') { this.push('heartbeat'); }
      }, EngagementTrackerService.HEARTBEAT_MS));
    });
  }

  private stopTimers(): void {
    this.timers.forEach((t) => clearInterval(t));
    this.timers = [];
  }

  /** Envoie la file d'attente. `unload` : la page se ferme, on utilise fetch keepalive. */
  private flush(unload: boolean): void {
    if (!this.queue.length) { return; }
    const batch = this.queue.splice(0, 500);
    const token = this.auth.getToken();
    if (!token) { return; }
    if (unload && typeof fetch !== 'undefined') {
      fetch(this.url, {
        method: 'POST',
        keepalive: true,
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify(batch)
      }).catch(() => undefined);
      return;
    }
    this.http.post(this.url, batch).subscribe({
      error: () => { this.queue.unshift(...batch); }   // hors ligne : on réessaiera au prochain envoi
    });
  }
}
