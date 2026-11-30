import { Component, ElementRef, HostListener, Input, OnDestroy, ViewChild } from '@angular/core';
import { NavigationStart, Router } from '@angular/router';
import { Subscription, filter } from 'rxjs';
import {
  ChatStreamEvent, PlatformAskResponse, PlatformCourseLink, PlatformSource
} from '../../models/course-analysis.model';
import { CourseAiService } from '../../services/course-ai.service';

/** Morceau de réponse mis en forme : paragraphe ou liste à puces. */
interface AnswerPart {
  kind: 'p' | 'ul';
  text?: string;
  items?: string[];
}

/** Un échange avec l'assistant du catalogue. */
interface PlatformTurn {
  question: string;
  /** pending : en attente ; streaming : la réponse s'écrit ; done : réponse finale vérifiée. */
  status: 'pending' | 'streaming' | 'done' | 'error';
  answer?: string;
  parts?: AnswerPart[];
  /** Réponse en direct : lignes déjà vérifiées et ligne en cours d'écriture. */
  lines?: string[];
  draft?: string;
  mode?: string;
  found?: boolean;
  course?: PlatformCourseLink | null;
  sources: PlatformSource[];
  related: PlatformCourseLink[];
  askedAt: number;
}

/**
 * Assistant IA du catalogue des cours.
 *
 * Un bouton fixé à droite (catalogue des cours et pages des cours) ouvre un panneau vertical où
 * l'apprenant pose n'importe quelle question sur les cours PUBLIÉS de la
 * plateforme. Le service IA choisit le cours qui répond (réponse vérifiée,
 * comme l'assistant d'un cours) et renvoie ses sources : chaque source
 * ouvre le cours à la bonne page.
 */
@Component({
  selector: 'app-course-assistant-panel',
  templateUrl: './course-assistant-panel.component.html',
  styleUrls: ['./course-assistant-panel.component.scss']
})
export class CourseAssistantPanelComponent implements OnDestroy {
  /** Catégories du catalogue : servent aux questions proposées (facultatif). */
  @Input() topics: string[] = [];

  @ViewChild('threadEnd') private threadEnd?: ElementRef<HTMLElement>;
  @ViewChild('questionInput') private questionInput?: ElementRef<HTMLTextAreaElement>;

  open = false;
  asking = false;
  question = '';
  chat: PlatformTurn[] = this.restoreChat();

  private static readonly STORAGE_KEY = 'wifak-assistant-catalogue';
  private static readonly THREAD_KEY = 'wifak-agent-thread';

  /** Conversation de l'agent (sa mémoire) : gardée pendant la session du navigateur. */
  private threadId = this.restoreThread();

  private navigation: Subscription;

  constructor(private courseAiService: CourseAiService, private router: Router) {
    // Changement de page (menu, lien d'une source…) : le panneau se referme.
    this.navigation = this.router.events
      .pipe(filter((e) => e instanceof NavigationStart))
      .subscribe(() => this.close());
  }

  ngOnDestroy(): void {
    this.navigation.unsubscribe();
  }

  /**
   * Ouvre un cours (à la page citée si elle est connue). Depuis la page d'un
   * autre cours, Angular réutiliserait le même composant sans recharger le
   * cours : on passe donc par le catalogue (sans changer l'adresse affichée)
   * pour que la page du cours demandé soit recréée.
   */
  go(courseId: number | string | null | undefined, page?: number | null, event?: Event): void {
    event?.preventDefault();
    if (courseId == null) { return; }
    const commands = ['/frontoffice/courses', courseId, 'ai'];
    const extras = page != null ? { queryParams: { src: page } } : {};
    this.close();
    if (/^\/frontoffice\/courses\/[^/]+\//.test(this.router.url)) {
      this.router.navigateByUrl('/frontoffice/courses', { skipLocationChange: true })
        .then(() => this.router.navigate(commands, extras));
    } else {
      this.router.navigate(commands, extras);
    }
  }

  /** Questions proposées quand la conversation est vide. */
  get suggestions(): string[] {
    const topics = (this.topics || [])
      .filter((t) => t && t !== 'Tous' && t.length <= 30)
      .slice(0, 2)
      .map((t) => `Quels cours parlent de ${t.toLowerCase()} ?`);
    return ['Quels sont les cours disponibles ?', ...topics];
  }

  toggle(): void {
    this.open ? this.close() : this.show();
  }

  show(): void {
    this.open = true;
    this.scrollToEnd();
    setTimeout(() => this.questionInput?.nativeElement.focus(), 250);
  }

  close(): void {
    this.open = false;
  }

  @HostListener('document:keydown.escape')
  onEscape(): void {
    if (this.open) { this.close(); }
  }

  /** Entrée envoie la question ; Maj + Entrée passe à la ligne. */
  onKeydown(event: KeyboardEvent): void {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      this.ask();
    }
  }

  askSuggestion(text: string): void {
    this.question = text;
    this.ask();
  }

  ask(): void {
    const question = this.question.trim();
    if (question.length < 3 || this.asking) {
      return;
    }
    const turn: PlatformTurn = { question, status: 'pending', sources: [], related: [], askedAt: Date.now() };
    this.chat = [...this.chat, turn];
    this.question = '';
    this.asking = true;
    this.scrollToEnd();

    // Agent conversationnel (LangGraph) : il se souvient de la conversation (threadId) ; la
    // réponse s'affiche pendant sa rédaction, puis la réponse vérifiée la remplace.
    this.courseAiService.agentStream(question, this.threadId, null, (event) => this.onStreamEvent(turn, event))
      .catch(() => {
        if (turn.status !== 'done') { this.setError(turn); }
      }).finally(() => {
      this.asking = false;
      this.chat = [...this.chat];
      this.saveChat();
      this.scrollToEnd();
    });
  }

  /** Un événement de la réponse en direct. */
  private onStreamEvent(turn: PlatformTurn, event: ChatStreamEvent): void {
    switch (event.type) {
      case 'course':
        turn.course = event.course || null;
        break;
      case 'reset':
        turn.lines = [];
        turn.parts = [];
        turn.draft = '';
        break;
      case 'draft':
        turn.status = 'streaming';
        turn.draft = event.text || '';
        break;
      case 'line':
        turn.status = 'streaming';
        turn.lines = [...(turn.lines || []), event.text || ''];
        turn.parts = this.formatAnswer(turn.lines.join('\n'));
        turn.draft = '';
        this.scrollToEnd();
        break;
      case 'drop':
        turn.draft = '';     // ligne non fondée sur le cours : retirée
        break;
      case 'final':
        this.applyResponse(turn, {
          question: turn.question,
          answer: event.answer || '',
          found: !!event.found,
          mode: event.mode || '',
          course: event.course || null,
          sources: event.sources || [],
          related: event.related || []
        });
        break;
      case 'error':
        this.setError(turn);
        break;
    }
  }

  /** Réponse finale vérifiée : remplace le texte affiché pendant la rédaction. */
  private applyResponse(turn: PlatformTurn, response: PlatformAskResponse): void {
    turn.status = 'done';
    turn.answer = response.answer;
    turn.mode = response.mode;
    turn.found = response.found;
    turn.course = response.course || null;
    turn.sources = response.sources || [];
    turn.related = (response.related || []).filter((c) => c && c.course_id != null);
    turn.lines = undefined;
    turn.draft = undefined;
    // Question sur le catalogue : la liste des cours est affichée en boutons cliquables.
    const parts = this.formatAnswer(response.answer);
    turn.parts = response.mode === 'catalog' && turn.related.length
      ? parts.filter((p) => p.kind === 'p')
      : parts;
    this.chat = [...this.chat];
  }

  private setError(turn: PlatformTurn): void {
    turn.status = 'error';
    turn.answer = "L'assistant est indisponible pour le moment. Réessaie dans un instant.";
    turn.draft = undefined;
    this.chat = [...this.chat];
  }

  /** Ligne en cours d'écriture : une ligne de liste « - … » s'affiche avec sa puce. */
  draftText(draft: string): string {
    return draft.replace(/^[-*•]\s*/, '• ');
  }

  retry(turn: PlatformTurn): void {
    this.chat = this.chat.filter((t) => t !== turn);
    this.question = turn.question;
    this.ask();
  }

  /** Nouvelle conversation : l'agent repart d'une mémoire vide. */
  clearChat(): void {
    this.chat = [];
    this.saveChat();
    this.threadId = CourseAiService.newThreadId();
    this.saveThread();
  }

  private restoreThread(): string {
    try {
      const saved = sessionStorage.getItem(CourseAssistantPanelComponent.THREAD_KEY);
      if (saved && /^[A-Za-z0-9_-]{6,64}$/.test(saved)) { return saved; }
    } catch {
      // stockage indisponible : nouvelle conversation
    }
    const id = CourseAiService.newThreadId();
    try { sessionStorage.setItem(CourseAssistantPanelComponent.THREAD_KEY, id); } catch { /* ignoré */ }
    return id;
  }

  private saveThread(): void {
    try { sessionStorage.setItem(CourseAssistantPanelComponent.THREAD_KEY, this.threadId); } catch { /* ignoré */ }
  }

  trackByTurn(_: number, turn: PlatformTurn): number {
    return turn.askedAt;
  }

  /** Autres cours qui parlent du sujet (sans le cours qui a répondu). */
  otherCourses(turn: PlatformTurn): PlatformCourseLink[] {
    const main = turn.course?.course_id;
    return turn.related.filter((c) => c.course_id !== main);
  }

  /**
   * Met en forme la réponse : les lignes commençant par « * », « - » ou « • »
   * deviennent une liste à puces, le reste reste en paragraphes.
   */
  private formatAnswer(answer: string): AnswerPart[] {
    const lines = (answer || '').replace(/\r/g, '').split('\n').map((l) => l.trim()).filter((l) => l.length);
    const parts: AnswerPart[] = [];
    for (const line of lines) {
      const bullet = line.match(/^[*•\-–]\s+(.*)$/);
      if (bullet) {
        const last = parts[parts.length - 1];
        if (last && last.kind === 'ul') {
          last.items!.push(bullet[1]);
        } else {
          parts.push({ kind: 'ul', items: [bullet[1]] });
        }
      } else {
        parts.push({ kind: 'p', text: line });
      }
    }
    return parts.length ? parts : [{ kind: 'p', text: answer }];
  }

  private scrollToEnd(): void {
    setTimeout(() => this.threadEnd?.nativeElement.scrollIntoView({ behavior: 'smooth', block: 'end' }), 60);
  }

  private saveChat(): void {
    try {
      const done = this.chat.filter((t) => t.status === 'done' || t.status === 'error');
      sessionStorage.setItem(CourseAssistantPanelComponent.STORAGE_KEY, JSON.stringify(done.slice(-30)));
    } catch {
      // Stockage indisponible (navigation privée…) : la conversation reste en mémoire.
    }
  }

  private restoreChat(): PlatformTurn[] {
    try {
      const raw = sessionStorage.getItem(CourseAssistantPanelComponent.STORAGE_KEY);
      const turns = raw ? JSON.parse(raw) as PlatformTurn[] : [];
      return Array.isArray(turns)
        ? turns.filter((t) => t && t.question && (t.status === 'done' || t.status === 'error'))
            .map((t) => ({ ...t, sources: t.sources || [], related: t.related || [] }))
        : [];
    } catch {
      return [];
    }
  }
}
