import { Component, OnDestroy, OnInit } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { forkJoin, of, Subscription, timer } from 'rxjs';
import { catchError } from 'rxjs/operators';

import { Course } from '../../models/course.model';
import { CourseService } from '../../services/course.service';
import {
  AuthenticityResult, AuthenticityRow,
  CourseEngagement, EngagementCourse, EngagementService, EngagementSession,
  EngagementSummary, LearnerProfile, ProfilesOverview, SessionAttention, SlideAttention, SlideStat
} from '../../services/engagement.service';

/**
 * Page « Engagement » du backoffice.
 *
 * Affiche les résultats calculés par le service Python (app/engagement) :
 *  - la carte des diapositives d'un cours (part d'apprenants distraits, HMM) ;
 *  - les séances du cours et la frise d'attention d'une séance ;
 *  - les profils (K-means), seulement quand il y a assez de données ;
 *  - l'authenticité des formations terminées, pour chaque cours obligatoire (liste des apprenants au clic).
 * La source des données (simulation ou plateforme) est toujours affichée.
 */
@Component({
  selector: 'app-engagement',
  templateUrl: './engagement.component.html',
  styleUrls: ['../tables/tables.component.scss', './engagement.component.scss']
})
export class EngagementComponent implements OnInit, OnDestroy {
  readonly Math = Math;
  summary: EngagementSummary | null = null;
  courses: EngagementCourse[] = [];
  selectedCourseId: number | null = null;
  course: CourseEngagement | null = null;
  sessions: EngagementSession[] = [];
  /** Pagination des listes : séances du cours et formations (authenticité). */
  readonly pageSize = 10;
  sessionsPage = 1;
  authPage = 1;
  /** Authenticité : cours obligatoires, formations terminées de chacun, cours ouvert. */
  mandatoryCourses: Course[] = [];
  mandatoryLoading = false;
  private authByCourse = new Map<number, AuthenticityRow[]>();
  authDate: string | null = null;
  selectedAuthCourseId: number | null = null;
  authenticityMissing = false;
  authenticityTraining = false;
  private authPoll?: Subscription;
  attention: SessionAttention | null = null;
  selectedSessionId: string | null = null;
  /** Profils V2 : cartes et liste des apprenants (filtre par profil, pagination). */
  profilesOverview: ProfilesOverview | null = null;
  learnerFilter: string | null = null;
  learnersPage = 1;

  hoveredSlide: SlideStat | null = null;
  hoveredStep: SlideAttention | null = null;

  loading = false;
  courseLoading = false;
  training = false;
  error = '';
  noResults = false;

  private poll?: Subscription;

  constructor(private engagement: EngagementService, private courseService: CourseService) {}

  ngOnInit(): void {
    this.load();
    this.loadMandatoryAuthenticity();
  }

  ngOnDestroy(): void {
    this.poll?.unsubscribe();
    this.authPoll?.unsubscribe();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.noResults = false;
    forkJoin({
      summary: this.engagement.summary(),
      courses: this.engagement.courses()
    }).subscribe({
      next: ({ summary, courses }) => {
        if (summary.aucun_resultat) {          // premier calcul en cours (ou échoué) : rien à afficher encore
          this.loading = false;
          this.noResults = true;
          if (summary.entrainement_en_cours) {
            this.watchTraining();
          } else if (summary.derniere_erreur) {
            this.error = `Le calcul a échoué : ${summary.derniere_erreur}`;
          }
          return;
        }
        this.summary = summary;
        this.courses = courses;
        this.loading = false;
        if (summary.entrainement_en_cours) {
          this.watchTraining();
        }
        this.loadProfiles();
        const keep = courses.find((c) => c.course_id === this.selectedCourseId);
        this.selectCourse(keep ? keep.course_id : (courses[0]?.course_id ?? null));
      },
      error: (err: HttpErrorResponse) => {
        this.loading = false;
        if (err.status === 404) {
          this.noResults = true;       // aucun calcul encore fait
        } else {
          this.error = this.message(err);
        }
      }
    });
  }

  selectCourse(courseId: number | null): void {
    this.selectedCourseId = courseId;
    this.course = null;
    this.sessions = [];
    this.sessionsPage = 1;
    this.attention = null;
    this.selectedSessionId = null;
    if (!courseId) {
      return;
    }
    this.courseLoading = true;
    forkJoin({
      course: this.engagement.course(courseId),
      sessions: this.engagement.courseSessions(courseId)
    }).subscribe({
      next: ({ course, sessions }) => {
        this.course = course;
        this.sessions = sessions;
        this.courseLoading = false;
        if (sessions.length) {
          this.openSession(sessions[0]);
        }
      },
      error: (err: HttpErrorResponse) => {
        this.courseLoading = false;
        this.error = this.message(err);
      }
    });
  }

  openSession(s: EngagementSession): void {
    this.selectedSessionId = s.session_id;
    this.attention = null;
    this.engagement.sessionAttention(s.session_id).subscribe({
      next: (a) => (this.attention = a),
      error: () => (this.attention = null)
    });
  }

  /** Relance le calcul sur les données de la plateforme, puis recharge la page à la fin. */
  retrain(): void {
    this.training = true;
    this.error = '';
    this.engagement.train('mysql').subscribe({
      next: () => this.watchTraining(),
      error: (err: HttpErrorResponse) => {
        this.training = false;
        this.error = this.message(err);
      }
    });
  }

  private watchTraining(): void {
    this.training = true;
    this.poll?.unsubscribe();
    this.poll = timer(3000, 4000).subscribe(() => {
      this.engagement.summary().pipe(catchError(() => of(null))).subscribe((s) => {
        if (s && !s.entrainement_en_cours) {
          this.poll?.unsubscribe();
          this.training = false;
          if (s.derniere_erreur) {
            this.error = `Le calcul a échoué : ${s.derniere_erreur}`;
          }
          this.load();
        }
      });
    });
  }

  // ── indice d'authenticité ─────────────────────────────────────────────────

  /** Cours obligatoires et mesure d'authenticité de chacune de leurs formations terminées. */
  loadMandatoryAuthenticity(): void {
    this.mandatoryLoading = true;
    this.authenticityMissing = false;
    this.courseService.getCourses().pipe(catchError(() => of([] as Course[]))).subscribe((courses) => {
      this.mandatoryCourses = (courses || []).filter((c) => c.mandatory)
        .sort((x, y) => x.title.localeCompare(y.title, 'fr'));
      if (!this.mandatoryCourses.length) {
        this.mandatoryLoading = false;
        return;
      }
      forkJoin(this.mandatoryCourses.map((c) => this.engagement.authenticity(c.id).pipe(
        catchError((err: HttpErrorResponse) => {
          if (err.status === 404) { this.authenticityMissing = true; }
          return of(null);
        })
      ))).subscribe((results) => {
        this.authByCourse.clear();
        this.authDate = null;
        let running = false;
        results.forEach((r, i) => {
          const rows = [...(r?.formations || [])].sort((x, y) => x.indice - y.indice);
          this.authByCourse.set(this.mandatoryCourses[i].id, rows);
          this.authDate = this.authDate || r?.date || null;
          running = running || !!r?.calcul_en_cours;
        });
        this.mandatoryLoading = false;
        if (this.selectedAuthCourseId === null || !this.mandatoryCourses.some((c) => c.id === this.selectedAuthCourseId)) {
          this.selectedAuthCourseId = this.mandatoryCourses[0].id;
          this.authPage = 1;
        }
        if (running) { this.watchAuthenticity(); }
      });
    });
  }

  /** Recalcule les mesures sur les données de la plateforme (quelques secondes). */
  recomputeAuthenticity(): void {
    this.authenticityTraining = true;
    this.engagement.trainAuthenticity().subscribe({
      next: () => this.watchAuthenticity(),
      error: (err: HttpErrorResponse) => {
        this.authenticityTraining = false;
        this.error = this.message(err);
      }
    });
  }

  private watchAuthenticity(): void {
    this.authenticityTraining = true;
    this.authPoll?.unsubscribe();
    this.authPoll = timer(2000, 3000).subscribe(() => {
      this.engagement.authenticity().pipe(catchError(() => of(null as AuthenticityResult | null))).subscribe((a) => {
        if (a && !a.calcul_en_cours) {
          this.authPoll?.unsubscribe();
          this.authenticityTraining = false;
          if (a.derniere_erreur) {
            this.error = `La mise à jour des mesures a échoué : ${a.derniere_erreur}`;
          }
          this.loadMandatoryAuthenticity();
        }
      });
    });
  }

  openAuthCourse(courseId: number): void {
    this.selectedAuthCourseId = courseId;
    this.authPage = 1;
  }

  authRowsOf(courseId: number): AuthenticityRow[] {
    return this.authByCourse.get(courseId) || [];
  }

  countOf(courseId: number, niveau: AuthenticityRow['niveau']): number {
    return this.authRowsOf(courseId).filter((r) => r.niveau === niveau).length;
  }

  get selectedAuthCourse(): Course | null {
    return this.mandatoryCourses.find((c) => c.id === this.selectedAuthCourseId) || null;
  }

  /** Apprenants du cours ouvert, les formations les plus douteuses d'abord. */
  get selectedAuthRows(): AuthenticityRow[] {
    return this.selectedAuthCourseId === null ? [] : this.authRowsOf(this.selectedAuthCourseId);
  }

  trackMandatory(_: number, c: Course): number {
    return c.id;
  }

  levelLabel(niveau: AuthenticityRow['niveau']): string {
    return { fiable: 'Fiable', a_verifier: 'À vérifier', douteux: 'Douteux' }[niveau] || niveau;
  }

  // ── données dérivées pour le modèle de page ──────────────────────────────────

  get isSimulation(): boolean {
    return !!this.summary?.simulation;
  }

  get sourceLabel(): string {
    const s = this.summary?.source || '';
    if (s === 'simulation') { return 'Données simulées'; }
    if (s === 'mysql') { return 'Données de la plateforme'; }
    return `Fichier ${s.split(/[\\/]/).pop()}`;
  }

  get minSessions(): number {
    return this.summary?.seuils?.min_seances ?? 30;
  }

  get demoSessions(): number {
    return this.summary?.n_seances_demo ?? 0;
  }

  get profilesPreTrained(): boolean {
    return this.summary?.profils?.mode === 'pre_entraine';
  }

  isDemo(sessionId: string): boolean {
    return sessionId.startsWith('demo-');
  }

  get attentionPreTrained(): boolean {
    return this.summary?.attention?.mode === 'pre_entraine';
  }

  get selectedCourse(): EngagementCourse | undefined {
    return this.courses.find((c) => c.course_id === this.selectedCourseId);
  }

  /** Diapositives à revoir : au moins la moitié des vues distraites (au moins 2 vues). */
  get slidesToReview(): SlideStat[] {
    return (this.course?.diapositives || [])
      .filter((s) => s.taux_distrait >= 0.5 && s.n_vues >= 2)
      .sort((a, b) => b.taux_distrait - a.taux_distrait)
      .slice(0, 3);
  }

  /** Profils V2 ; null avec un service qui n'a que la V1 (l'affichage d'avant reste). */
  loadProfiles(): void {
    this.engagement.profiles().pipe(catchError(() => of(null))).subscribe((p) => {
      this.profilesOverview = p && p.version === 2 ? p : null;
      this.learnersPage = 1;
    });
  }

  get profileCards(): { name: string; n: number; preuve: string; composition: { source: string; pct: number }[];
                         alerte: string | null; action: string }[] {
    const p = this.profilesOverview;
    if (!p) {
      return [];
    }
    return Object.keys(p.preuves).map((name) => {
      const src = p.sources[name];
      return {
        name, n: src?.n ?? 0, preuve: p.preuves[name],
        composition: Object.entries(src?.composition || {}).map(([source, v]) => ({ source, pct: Math.round(100 * v) })),
        alerte: src?.alerte || null, action: this.actionFor(name, p.codes?.[name])
      };
    }).sort((a, b) => b.n - a.n);
  }

  /** Employés réels d'abord, puis démonstration, puis simulation ; ordre stable à l'intérieur. */
  get filteredLearners(): LearnerProfile[] {
    const order: { [s: string]: number } = { reel: 0, demonstration: 1, simulation: 2 };
    const all = [...(this.profilesOverview?.apprenants || [])]
      .sort((a, b) => (order[a.source] ?? 3) - (order[b.source] ?? 3));
    return this.learnerFilter ? all.filter((l) => l.profil === this.learnerFilter) : all;
  }

  get pagedLearners(): LearnerProfile[] {
    const start = (this.learnersPage - 1) * this.pageSize;
    return this.filteredLearners.slice(start, start + this.pageSize);
  }

  get learnerPages(): number {
    return Math.max(1, Math.ceil(this.filteredLearners.length / this.pageSize));
  }

  filterLearners(name: string | null): void {
    this.learnerFilter = this.learnerFilter === name ? null : name;
    this.learnersPage = 1;
  }

  /** Action SUGGÉRÉE au formateur (jamais automatique, jamais une sanction).
   *  Choisie d'après le CODE du profil : on peut renommer un profil sans changer les recommandations. */
  actionFor(profil: string, code?: string | null): string {
    const c = code || this.codeFromName(profil);
    const p = profil.toLowerCase();
    if (c === 'SUPERFICIEL') {
      return 'Proposer un quiz de vérification sur les diapositives survolées.';
    }
    if (c === 'DISPERSE') {
      return 'Conseiller des séances plus courtes, sans autre onglet ouvert.';
    }
    if (c === 'PEU_ACTIF') {
      return 'Relancer l\'apprenant (rappel de l\'échéance du cours).';
    }
    if (p.includes('progression faible') || p.includes('irrégulier')) {
      return 'Vérifier un éventuel décrochage : relance personnalisée.';
    }
    if (c === 'ACTIF' || c === 'ACTIF_APPROFONDI') {
      return 'Rien à corriger : proposer des cours d\'approfondissement.';
    }
    return 'Observer l\'évolution sur les prochaines séances.';
  }

  /** Code d'un profil d'après son nom, quand le service ne le fournit pas (résultats calculés avant l'ajout
   *  des codes) : reconnaît les nouveaux noms et les anciens. */
  private codeFromName(profil: string): string {
    const p = (profil || '').toLowerCase();
    if (p.startsWith('profil mixte') || p.startsWith('profil intermédiaire')) {
      return 'MIXTE';
    }
    if (p.includes('superficielle') || p.includes('survoleur')) {
      return 'SUPERFICIEL';
    }
    if (p.includes('dispersée') || p.includes('distrait')) {
      return 'DISPERSE';
    }
    if (p.includes('peu actif') || p.includes('inactif')) {
      return 'PEU_ACTIF';
    }
    if (p.includes('approfondi')) {
      return 'ACTIF_APPROFONDI';
    }
    if (p.startsWith('actif') || p.includes('attentif')) {
      return 'ACTIF';
    }
    return '';
  }

  statutLabel(s: string): string {
    return s === 'provisoire' ? 'Provisoire' : s === 'ambigu' ? 'À confirmer' : 'Confirmé';
  }

  /** Explication en langage courant (info-bulle du statut). */
  statutHelp(s: string): string {
    if (s === 'provisoire') {
      return 'Moins de 3 séances : le profil est indicatif et peut changer rapidement.';
    }
    if (s === 'ambigu') {
      return 'Le comportement est presque aussi proche d\'un autre profil : à confirmer sur les prochaines séances.';
    }
    return 'Au moins 3 séances et un comportement nettement proche de ce profil.';
  }

  /** Niveau de confiance en mots (au lieu d'un pourcentage seul). */
  confidenceLabel(c: number): string {
    return c >= 0.5 ? 'élevée' : c >= 0.25 ? 'moyenne' : 'faible';
  }

  /** Évolution du profil sur les fenêtres de 3 séances : « Lecture superficielle → Actif ». */
  trajectoryText(l: LearnerProfile): string {
    const pts = l.trajectoire?.points || [];
    const seq: string[] = [];
    for (const p of pts) {
      if (seq[seq.length - 1] !== p.profil) {
        seq.push(p.profil);
      }
    }
    return seq.join(' → ');
  }

  trendLabel(l: LearnerProfile): string {
    const t = l.trajectoire?.tendance;
    return t === 'stable' ? 'Stable' : t === 'en évolution' ? 'En évolution' : 'Pas encore mesurable';
  }

  /** Apprenants et séances par source, pour le bandeau de séparation des données. */
  get sourceCounts(): { source: string; apprenants: number; seances: number }[] {
    const p = this.profilesOverview?.par_source || {};
    return ['reel', 'demonstration', 'simulation'].filter((k) => p[k])
      .map((k) => ({ source: k, apprenants: p[k].apprenants, seances: p[k].seances }));
  }

  sourceName(s: string): string {
    return s === 'reel' ? 'réel' : s === 'demonstration' ? 'démonstration' : s;
  }

  get profileRows(): { name: string; count: number; pct: number }[] {
    const p = this.course?.profils || {};
    const total = Object.values(p).reduce((a, b) => a + b, 0);
    return Object.entries(p)
      .map(([name, count]) => ({ name, count, pct: total ? Math.round((100 * count) / total) : 0 }))
      .sort((a, b) => b.count - a.count);
  }

  get averageConcentration(): number | null {
    const v = this.sessions.map((s) => s.concentration).filter((c): c is number => c !== null && c !== undefined);
    return v.length ? Math.round(v.reduce((a, b) => a + b, 0) / v.length) : null;
  }

  /** Couleur d'une part de distraction : vert (0) -> orange -> rouge (1). */
  heat(rate: number): string {
    const r = Math.max(0, Math.min(1, rate));
    const hue = 140 - 140 * r;          // 140 = vert, 0 = rouge
    return `hsl(${hue}, 62%, ${46 - 6 * r}%)`;
  }

  stepClass(step: SlideAttention): string {
    if (step.etat === 'A') { return 'ok'; }
    return 'warn-' + step.etat_detail.replace(/\s+/g, '-');
  }

  pct(v: number | null | undefined): string {
    return v === null || v === undefined ? '—' : `${Math.round(100 * v)} %`;
  }

  seconds(v: number): string {
    if (v < 60) { return `${Math.round(v)} s`; }
    const m = Math.floor(v / 60);
    const s = Math.round(v % 60);
    return `${m} min ${s.toString().padStart(2, '0')}`;
  }

  date(value?: string | null, withTime = true): string {
    if (!value) { return '—'; }
    const d = new Date(value);
    return withTime
      ? d.toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
      : d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' });
  }

  trackSession(_: number, s: EngagementSession): string {
    return s.session_id;
  }

  private message(err: HttpErrorResponse): string {
    if (err.status === 0) { return 'Le serveur ne répond pas.'; }
    if (err.status === 503) { return 'Le service d\'analyse (Python, port 8001) ne répond pas. Lance-le puis réessaie.'; }
    if (err.status === 403) { return 'Accès réservé aux administrateurs et aux statistiques.'; }
    return err.error?.message || err.error?.detail || 'Erreur lors du chargement de l\'engagement.';
  }

  // ═════════ Affichage « Centré sur les apprenants » (aides d'affichage) ═════════

  /** Formations terminées « à vérifier » ou « douteuses », tous cours obligatoires confondus. */
  get toVerifyCount(): number {
    return this.mandatoryCourses.reduce((total, c) =>
      total + this.countOf(c.id, 'a_verifier') + this.countOf(c.id, 'douteux'), 0);
  }

  private readonly profilePalette = ['#14355E', '#1C4E8B', '#E0A030', '#CE2A3D', '#808C8C', '#3B7AC4', '#2A62A6'];

  profileColor(index: number): string {
    return this.profilePalette[index % this.profilePalette.length];
  }

  learnerInitials(name?: string | null): string {
    return (name || '?').split(' ').filter(Boolean).map((w) => w[0]).slice(0, 2).join('').toUpperCase();
  }
}
