import { Component, ElementRef, HostListener, OnDestroy, ViewChild } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { finalize } from 'rxjs';
import {
  AskResponse, ChatStreamEvent, CourseAnalysis, SearchResponse, TextBlock
} from '../../models/course-analysis.model';
import { CourseAiService } from '../../services/course-ai.service';
import { CourseReview, CourseReviewService, CourseReviewSummary } from '../../services/course-review.service';
import { CourseProgress, LearningProgressService, QuizEndReason } from '../../services/learning-progress.service';
import { PointsService } from '../../services/points.service';
import { AuthService } from '../../services/auth.service';
import { EngagementTrackerService } from '../../services/engagement-tracker.service';
import { ReaderPosition } from '../../components/course-reader/course-reader.component';
import { QuizLockService } from '../../services/quiz-lock.service';

/** Morceau de réponse mis en forme : paragraphe ou liste à puces. */
export interface AnswerPart {
  kind: 'p' | 'ul';
  text?: string;
  items?: string[];
}

/** Un échange de la conversation avec l'assistant (question + réponse). */
export interface ChatTurn {
  question: string;
  /** pending : en attente ; streaming : la réponse s'écrit ; done : réponse finale vérifiée. */
  status: 'pending' | 'streaming' | 'done' | 'error';
  answer?: string;
  parts?: AnswerPart[];
  /** Réponse en direct : lignes déjà vérifiées et ligne en cours d'écriture. */
  lines?: string[];
  draft?: string;
  /** Réponse non vérifiée : l'agent ne l'affiche pas et renvoie aux passages du cours. */
  failed?: boolean;
  sources: TextBlock[];
  askedAt: number;
}

export interface TextSegment {
  text: string;
  bold: boolean;
}

/** Bloc du résumé du cours (affiché sur la diapositive d'accueil). */
export interface SummaryBlock {
  kind: 'brief' | 'heading' | 'list' | 'para';
  text?: string;
  icon?: string;
  tone?: string;
  segments?: TextSegment[];
  items?: TextSegment[][];
}

export interface SlideBlock {
  kind: 'text' | 'list' | 'definition' | 'example' | 'table' | 'image' | 'formula' | 'box';
  content?: string;
  image?: string;
  title?: string | null;
  indentLevel?: number;
  isBold?: boolean;
  isNumbered?: boolean;
  // Glyphe de puce RÉEL tel qu'il apparaît dans le PDF (■ ▪ • – — ● …) :
  // affiché tel quel plutôt qu'un symbole générique déduit du niveau.
  marker?: string | null;
  // Contenu découpé en fragments {texte, gras} à partir de `bold_ranges` :
  // permet de reproduire un mot/une expression en gras À L'INTÉRIEUR d'une
  // phrase, sans jamais toucher au texte lui-même (pas de balisage inséré).
  segments?: TextSegment[];
  // Disposition d'origine : les blocs partageant un même `layoutRow` étaient
  // CÔTE À CÔTE dans le PDF (texte en regard du schéma qu'il commente) et
  // doivent être rendus sur une même rangée, dans l'ordre de `layoutCol`.
  // `layoutWidth` = part de la largeur de page réellement occupée (0-1).
  layoutRow?: number | null;
  layoutCol?: number | null;
  // Taille et alignement d'origine d'un visuel, en fractions de la largeur de
  // page (0-1) : un schéma qui occupait un tiers du slide, aligné à gauche,
  // est rendu sur un tiers du slide, aligné à gauche.
  layoutWidth?: number | null;
  layoutLeft?: number | null;
}

/** Une colonne d'une rangée : un ou plusieurs blocs empilés verticalement. */
export interface SlideColumn {
  blocks: SlideBlock[];
  width: number;
}

/** Une rangée de la diapositive : une seule colonne = flux vertical normal. */
export interface SlideRow {
  columns: SlideColumn[];
}

export interface CourseSlide {
  title: string;
  subtitle?: string;
  type: 'intro' | 'chapter' | 'subchapter' | 'quiz' | 'review';
  content: string;
  important_points: string[];
  images: string[];
  blocks?: SlideBlock[];
  // Blocs regroupes en rangees (cf. `buildRows`) : c'est ce que le gabarit
  // parcourt, afin de restituer les dispositions cote a cote du PDF.
  rows?: SlideRow[];
  pageNumber?: number;
}

/** Entrée du sommaire de gauche : un chapitre (et ses sections), l'accueil, le quiz ou l'avis. */
export interface OutlineEntry {
  /** Première et dernière diapositive couvertes par l'entrée. */
  index: number;
  end: number;
  title: string;
  /** Numéro du chapitre (1, 2, 3…) ; absent pour l'accueil, le quiz et l'avis. */
  number?: number;
  /** Icône Font Awesome de l'accueil, du quiz et de l'avis. */
  icon?: string;
  sections: { index: number; title: string }[];
}

@Component({
  selector: 'app-ai-analysis',
  templateUrl: './ai-analysis.component.html',
  styleUrls: ['./ai-analysis.component.scss']
})
export class AiAnalysisComponent implements OnDestroy {
  analysis: CourseAnalysis | null = null;
  searchResponse: SearchResponse | null = null;

  // Conversation avec l'assistant : chaque question posée reste affichée avec
  // sa réponse (historique conservé pendant la session du navigateur).
  chat: ChatTurn[] = [];
  @ViewChild('chatEnd') private chatEnd?: ElementRef<HTMLElement>;

  loading = false;
  searching = false;
  asking = false;
  error = '';
  searchQuery = '';
  question = '';
  
  // Tabs for additional tools
  // « Lecture du cours » (lecteur continu, par défaut) ; les diapositives
  // restent disponibles et portent le quiz et l'avis de fin de cours.
  activeTab: 'reader' | 'slides' | 'assistant' | 'search' = 'reader';
  
  // Slides navigation
  slides: CourseSlide[] = [];
  /** Sommaire affiché à gauche des diapositives (chapitres et sections). */
  outline: OutlineEntry[] = [];
  @ViewChild('outlineList') private outlineList?: ElementRef<HTMLElement>;
  /** Résumé structuré (En bref, Notions clés, À retenir, Points de vigilance). */
  summaryBlocks: SummaryBlock[] = [];
  currentSlideIndex = 0;
  /** Le suivi d'engagement a démarré (diapositives prêtes et progression chargée). */
  private trackingStarted = false;
  
  selectedAnswers: Record<number, string> = {};
  courseId?: number;

  // Avis de fin de cours : c'est la toute dernière page du cours (la note
  // n'est plus saisie dans le backoffice).
  reviewSummary: CourseReviewSummary | null = null;
  reviewRating = 0;
  hoverRating = 0;
  reviewComment = '';
  editingReview = false;
  savingReview = false;
  reviewError = '';
  reviewSaved = false;
  readonly starValues = [1, 2, 3, 4, 5];

  // Suivi de lecture : page consultée et temps passé, enregistrés côté
  // serveur pour la page « Progress » et pour reprendre là où on s'est arrêté.
  myProgress: CourseProgress | null = null;
  resumedAtSlide: number | null = null;
  private progressLoaded = false;
  private progressSaveTimer?: ReturnType<typeof setTimeout>;
  private heartbeatTimer?: ReturnType<typeof setInterval>;
  private lastProgressSentAt = Date.now();
  private quizSaveTimer?: ReturnType<typeof setTimeout>;

  // ── Quiz surveillé ─────────────────────────────────────────────────────
  // Le quiz ne commence qu'après confirmation (fenêtre « Commencer le quiz ? »).
  // Pendant le quiz : pas d'assistant ni de recherche, pas de retour aux
  // diapositives ; changer d'onglet ou quitter la page termine le quiz.
  // La note est celle obtenue au moment où le quiz se termine.
  showQuizConfirm = false;
  showQuizFinishConfirm = false;
  quizInProgress = false;
  startingQuiz = false;
  quizNotice = '';
  private quizNoticeTimer?: ReturnType<typeof setTimeout>;
  private finishingQuiz = false;
  private localQuizFinished = false;
  private localEndReason: QuizEndReason | null = null;

  // Affichage COMPACT : reproduire au pixel près la position/largeur de chaque
  // bloc dans le PDF laissait de grands espaces vides (un paragraphe cantonné à
  // 45 % à gauche, une petite image isolée en haut à droite occupant toute une
  // rangée). En mode compact, les blocs ISOLÉS reprennent la pleine largeur
  // (texte) ou une taille de référence centrée (images) ; les vraies rangées
  // CÔTE À CÔTE détectées dans le PDF (texte en regard de son schéma) sont
  // conservées. Mettre `false` restaure la reproduction fidèle des positions.
  readonly compactLayout = true;

  constructor(
    private courseAiService: CourseAiService,
    private courseReviewService: CourseReviewService,
    private learningProgressService: LearningProgressService,
    private pointsService: PointsService,
    private authService: AuthService,
    private tracker: EngagementTrackerService,
    private quizLock: QuizLockService,
    private route: ActivatedRoute,
    private router: Router
  ) {
    const id = this.route.snapshot.paramMap.get('id');
    if (id) {
      this.courseId = Number(id);
      // Un cours « Vidéo » s'ouvre dans le lecteur vidéo, un cours rédigé
      // dans le studio (« cours vide ») dans le lecteur de chapitres.
      this.courseAiService.getCourseType(this.courseId).subscribe({
        next: (course) => {
          if (course?.contentType === 'VIDEO') {
            this.router.navigate(['/frontoffice/courses', this.courseId, 'video'], { replaceUrl: true });
          } else if (course?.contentType === 'EMPTY') {
            this.router.navigate(['/frontoffice/courses', this.courseId, 'read'], { replaceUrl: true });
          }
        },
        error: () => undefined
      });
      this.chat = this.restoreChat();
      this.loadPublishedAnalysis(this.courseId);
      this.loadReviews();
      // Toutes les minutes, on enregistre le temps passé sur le cours.
      this.heartbeatTimer = setInterval(() => this.saveProgress(), 60000);
    }
  }

  ngOnDestroy(): void {
    // Quitter la page pendant le quiz le termine (la note est figée).
    if (this.quizInProgress) { this.finishQuiz('QUITTE'); }
    this.quizLock.set(false);
    if (this.quizNoticeTimer) { clearTimeout(this.quizNoticeTimer); }
    this.tracker.endCourse();
    if (this.heartbeatTimer) { clearInterval(this.heartbeatTimer); }
    if (this.progressSaveTimer) { clearTimeout(this.progressSaveTimer); }
    if (this.quizSaveTimer) {
      clearTimeout(this.quizSaveTimer);
      this.saveQuizAnswers();
    }
    // Dernier enregistrement en quittant la page.
    this.saveProgress();
  }

  // Generate linear slides from chapters and subchapters
  /**
   * Sous-titre de la diapositive de titre : première sous-section du premier
   * chapitre, lorsqu'elle complète réellement le titre du cours.
   *
   * Elle est écartée si elle répète le titre, ou s'il s'agit d'un intitulé
   * fabriqué par le service pour nommer une section d'ouverture sans nom
   * propre — ce ne sont pas des informations du document.
   */
  private introSubtitle(): string | undefined {
    const chapters = this.analysis?.chapters;
    if (!chapters || !chapters.length) { return undefined; }
    const first = chapters[0];
    const candidate = (first.subchapters && first.subchapters.length)
      ? (first.subchapters[0].title || '').trim()
      : '';
    if (!candidate) { return undefined; }
    const fabriques = ['introduction', 'contenu principal', 'section'];
    const titre = (this.analysis?.title || '').trim().toLowerCase();
    if (fabriques.includes(candidate.toLowerCase()) || candidate.toLowerCase() === titre) {
      return undefined;
    }
    return candidate;
  }

  /** Nombre de diapositives de contenu (hors titre et hors quiz). */
  get contentSlideCount(): number {
    return this.slides.filter((s) => s.type === 'chapter' || s.type === 'subchapter').length;
  }

  /**
   * Transforme le résumé Markdown produit par le service d'IA en blocs
   * affichables : « En bref », titres de section, listes à puces et
   * paragraphes, avec les termes en **gras** conservés.
   */
  parseSummary(markdown: string): SummaryBlock[] {
    const blocks: SummaryBlock[] = [];
    let list: TextSegment[][] | null = null;
    const closeList = () => {
      if (list && list.length) {
        blocks.push({ kind: 'list', items: list });
      }
      list = null;
    };
    for (const rawLine of (markdown || '').replace(/\r\n/g, '\n').split('\n')) {
      const line = rawLine.trim();
      if (!line) {
        closeList();
        continue;
      }
      const brief = line.match(/^\*\*\s*En bref\s*:?\s*\*\*\s*:?\s*(.*)$/i);
      const heading = line.match(/^#{1,6}\s+(.+)$/);
      const bullet = line.match(/^(?:[-*•▪]|\d+[.)])\s+(.+)$/);
      if (brief) {
        closeList();
        blocks.push({ kind: 'brief', segments: this.boldSegments(brief[1]) });
      } else if (heading) {
        closeList();
        const text = heading[1].replace(/\*\*/g, '').replace(/:$/, '').trim();
        blocks.push({ kind: 'heading', text, ...this.summaryHeadingStyle(text) });
      } else if (bullet) {
        list = list || [];
        list.push(this.boldSegments(bullet[1]));
      } else if (list && list.length) {
        // Ligne de continuation d'une puce
        list[list.length - 1].push({ text: ' ' + line, bold: false });
      } else {
        blocks.push({ kind: 'para', segments: this.boldSegments(line) });
      }
    }
    closeList();
    return blocks;
  }

  private boldSegments(text: string): TextSegment[] {
    const segments: TextSegment[] = [];
    const re = /\*\*(.+?)\*\*/g;
    let last = 0;
    let match: RegExpExecArray | null;
    while ((match = re.exec(text)) !== null) {
      if (match.index > last) {
        segments.push({ text: text.slice(last, match.index), bold: false });
      }
      segments.push({ text: match[1], bold: true });
      last = match.index + match[0].length;
    }
    if (last < text.length) {
      segments.push({ text: text.slice(last), bold: false });
    }
    return segments.map((s) => ({ ...s, text: s.text.replace(/\*/g, '') }));
  }

  private summaryHeadingStyle(text: string): { icon: string; tone: string } {
    const t = text.toLowerCase();
    if (t.includes('notion')) { return { icon: 'fa-lightbulb', tone: 'notions' }; }
    if (t.includes('retenir')) { return { icon: 'fa-check-circle', tone: 'retain' }; }
    if (t.includes('vigilance') || t.includes('attention')) { return { icon: 'fa-exclamation-triangle', tone: 'warning' }; }
    return { icon: 'fa-bookmark', tone: 'default' };
  }

  buildSlides(): void {
    if (!this.analysis) return;
    
    this.slides = [];
    
    // 1. Diapositive de TITRE, présentée avant le cours lui-même.
    //    Le sous-titre reprend la première sous-section du premier chapitre
    //    quand elle apporte une information distincte du titre : sur une page
    //    de garde, titre et sous-titre sont deux lignes voisines (« DevOps »
    //    puis « Chapitre 3 : La livraison continue - Docker »), et n'en
    //    afficher qu'une perdait la moitié de l'intitulé du cours.
    this.summaryBlocks = this.parseSummary(this.analysis.detailed_summary || this.analysis.short_summary || '');
    this.slides.push({
      title: this.analysis.title,
      subtitle: this.introSubtitle(),
      type: 'intro',
      content: this.analysis.detailed_summary || this.analysis.short_summary,
      // Mots-clés propres au cours (repli : anciens « concepts importants »).
      important_points: (this.analysis.keywords?.length ? this.analysis.keywords : this.analysis.important_concepts).slice(0, 10),
      images: []
    });

    // 2. Chapters/Subchapters : on privilégie l'ordre RÉEL du cours via
    // structured_content (texte, listes, images et formules intercalés à leur
    // vraie place, comme dans le slide d'origine). Repli sur les chapitres si
    // structured_content est absent (anciennes analyses).
    if (this.analysis.structured_content && this.analysis.structured_content.length) {
      this.buildSlidesFromStructuredContent();
    } else {
      this.buildSlidesFromChapters();
    }

    // 3. Quiz Slide (Appended at the end of all slides)
    if (this.analysis.quiz && this.analysis.quiz.length) {
      this.slides.push({
        title: 'Quiz de validation de connaissances',
        type: 'quiz',
        content: 'Réponds aux questions ci-dessous pour tester ta compréhension du cours.',
        important_points: [],
        images: []
      });
    }

    // 4. Toute dernière page : avis et note du cours. L'atteindre signifie
    //    que le cours a été lu jusqu'au bout.
    this.slides.push({
      title: 'Ton avis sur le cours',
      type: 'review',
      content: '',
      important_points: [],
      images: []
    });

    this.outline = this.buildOutline();
  }

  // ────────────────────────────────────────────────────────────────────
  // SOMMAIRE DE GAUCHE : chapitres du cours, chapitre courant mis en avant
  // ────────────────────────────────────────────────────────────────────

  /**
   * Une entrée par chapitre (ses sections regroupées dessous), plus l'accueil,
   * le quiz et l'avis. Chaque entrée couvre ses diapositives jusqu'à l'entrée
   * suivante : on sait ainsi dans quel chapitre se trouve la page affichée.
   */
  private buildOutline(): OutlineEntry[] {
    const entries: OutlineEntry[] = [];
    let chapterNumber = 0;
    this.slides.forEach((slide, index) => {
      const last = entries[entries.length - 1];
      if (slide.type === 'subchapter' && last && last.number !== undefined) {
        last.sections.push({ index, title: slide.title || 'Section' });
        return;
      }
      const entry: OutlineEntry = { index, end: index, title: slide.title || 'Sans titre', sections: [] };
      if (slide.type === 'intro') {
        entry.title = 'Accueil';
        entry.icon = 'fa-house';
      } else if (slide.type === 'quiz') {
        entry.title = 'Quiz';
        entry.icon = 'fa-circle-question';
      } else if (slide.type === 'review') {
        entry.title = 'Ton avis';
        entry.icon = 'fa-star';
      } else {
        chapterNumber += 1;
        entry.number = chapterNumber;
      }
      entries.push(entry);
    });
    entries.forEach((entry, k) => {
      entry.end = k + 1 < entries.length ? entries[k + 1].index - 1 : this.slides.length - 1;
    });
    return entries;
  }

  /** Le chapitre qui contient la page affichée. */
  isEntryActive(entry: OutlineEntry): boolean {
    return this.currentSlideIndex >= entry.index && this.currentSlideIndex <= entry.end;
  }

  /** Chapitre déjà parcouru en entier (pendant cette visite ou une précédente). */
  isEntryRead(entry: OutlineEntry): boolean {
    const reached = Math.max(this.currentSlideIndex, this.myProgress?.maxSlideIndex ?? -1);
    return !this.isEntryActive(entry) && entry.end <= reached;
  }

  /** Garde le chapitre courant visible dans le sommaire quand on change de page. */
  private revealActiveChapter(): void {
    setTimeout(() => {
      const list = this.outlineList?.nativeElement;
      const item = list?.querySelector<HTMLElement>('.outline-item.active');
      if (!list || !item) { return; }
      const top = item.offsetTop;
      if (top < list.scrollTop || top + item.offsetHeight > list.scrollTop + list.clientHeight) {
        list.scrollTop = Math.max(0, top - list.clientHeight / 3);
      }
    });
  }

  /** Libellé du badge affiché en haut à droite de chaque page. */
  badgeLabel(type: CourseSlide['type']): string {
    const labels: Record<CourseSlide['type'], string> = {
      intro: 'ACCUEIL', chapter: 'CHAPITRE', subchapter: 'SECTION', quiz: 'QUIZ', review: 'AVIS'
    };
    return labels[type];
  }

  // Découpe `text` en fragments {texte, gras} à partir des intervalles
  // `bold_ranges` (calculés côté backend depuis les spans PyMuPDF) : reproduit
  // un mot/une expression en gras À L'INTÉRIEUR d'une phrase, exactement comme
  // dans le PDF, sans jamais insérer de balisage dans le texte lui-même.
  /**
   * Largeur d'affichage d'un visuel, en % de la largeur de la diapositive,
   * reprise de la taille qu'il occupait réellement dans le PDF. `null` =
   * laisser la feuille de style décider (comportement historique).
   *
   * Dans une rangée côte à côte, la colonne porte déjà cette proportion : le
   * visuel occupe alors 100 % de SA colonne, et forcer une seconde fois le
   * pourcentage de page le rétrécirait deux fois.
   */
  figureWidth(b: SlideBlock, inRow: boolean): number | null {
    if (this.compactLayout || inRow || b.layoutWidth == null || b.layoutWidth <= 0) {
      return null;
    }
    return b.layoutWidth * 100;
  }

  /**
   * Marge à gauche d'un visuel, en % de la largeur de la diapositive, pour
   * restituer son alignement d'origine (collé à gauche, décalé, centré…) au
   * lieu de centrer systématiquement toutes les images.
   *
   * Retourne 0 — et non `null` — pour un visuel réellement collé au bord
   * gauche : `null` laisserait la règle `margin: auto` le recentrer.
   */
  figureLeft(b: SlideBlock, inRow: boolean): number | null {
    if (this.compactLayout || inRow || b.layoutWidth == null || b.layoutLeft == null) {
      return null;
    }
    return b.layoutLeft * 100;
  }

  /** Vrai si le visuel porte sa taille/position réelles issues du PDF. */
  hasRealSize(b: SlideBlock, inRow: boolean): boolean {
    return this.figureWidth(b, inRow) !== null;
  }

  /**
   * Largeur d'un bloc de TEXTE, en % de la largeur de la diapositive, reprise
   * de la place qu'il occupait dans le PDF : un paragraphe cantonné à la
   * moitié droite du slide d'origine ne s'étale plus sur toute la largeur.
   *
   * Comme pour les visuels, on ne l'applique pas dans une rangée côte à côte :
   * la colonne porte déjà la proportion.
   */
  textWidth(b: SlideBlock, inRow: boolean): number | null {
    if (this.compactLayout || inRow || b.layoutWidth == null || b.layoutWidth <= 0) {
      return null;
    }
    return b.layoutWidth * 100;
  }

  /** Marge à gauche d'un bloc de texte, en % (0 inclus : voir `figureLeft`). */
  textLeft(b: SlideBlock, inRow: boolean): number | null {
    if (this.compactLayout || inRow || b.layoutWidth == null || b.layoutLeft == null) {
      return null;
    }
    return b.layoutLeft * 100;
  }

  /**
   * Marge à gauche d'un élément de LISTE, sous forme de valeur CSS complète.
   *
   * Deux sources d'indentation se disputent ici la même propriété : le niveau
   * d'imbrication de la puce (retrait de 20 px par niveau) et la position
   * réelle mesurée dans le PDF. Quand cette dernière est connue, elle est
   * prioritaire : elle EXPRIME DÉJÀ l'imbrication, au point près, et cumuler
   * les deux décalerait la puce deux fois.
   */
  listMargin(b: SlideBlock, inRow: boolean): string {
    const left = this.textLeft(b, inRow);
    if (left !== null) {
      return `${left}%`;
    }
    return `${((b.indentLevel || 1) - 1) * 20}px`;
  }

  /**
   * Regroupe les blocs d'une diapositive en RANGÉES.
   *
   * Les blocs qui étaient réellement côte à côte dans le PDF portent tous le
   * même `layoutRow` (calculé côté service à partir de la géométrie de la
   * page) : ils forment une rangée à plusieurs colonnes, ordonnée par
   * `layoutCol`, chaque colonne conservant la part de largeur qu'elle occupait
   * dans le document d'origine. Tous les autres blocs restent en flux vertical
   * normal, dans une rangée à colonne unique — le comportement historique.
   */
  private buildRows(blocks: SlideBlock[]): SlideRow[] {
    const rows: SlideRow[] = [];
    let index = 0;
    while (index < blocks.length) {
      const block = blocks[index];
      const rowId = block.layoutRow;
      if (rowId === null || rowId === undefined) {
        rows.push({ columns: [{ blocks: [block], width: 1 }] });
        index += 1;
        continue;
      }
      // Les blocs d'une même rangée sont contigus (garanti côté service).
      const members: SlideBlock[] = [];
      while (index < blocks.length && blocks[index].layoutRow === rowId) {
        members.push(blocks[index]);
        index += 1;
      }
      const byColumn = new Map<number, SlideBlock[]>();
      for (const member of members) {
        const col = member.layoutCol ?? 0;
        if (!byColumn.has(col)) { byColumn.set(col, []); }
        byColumn.get(col)!.push(member);
      }
      const columns: SlideColumn[] = [...byColumn.keys()].sort((a, b) => a - b)
        .map((col) => {
          const columnBlocks = byColumn.get(col)!;
          const widths = columnBlocks
            .map((blk) => blk.layoutWidth)
            .filter((w): w is number => typeof w === 'number' && w > 0);
          return {
            blocks: columnBlocks,
            width: widths.length ? Math.max(...widths) : 1,
          };
        });
      // Une rangée d'une seule colonne n'apporte rien : on la traite comme du
      // flux vertical normal pour ne pas contraindre inutilement la largeur.
      if (columns.length <= 1) {
        rows.push({ columns: [{ blocks: members, width: 1 }] });
      } else {
        rows.push({ columns });
      }
    }
    return rows;
  }

  private segmentsFromRanges(text: string, ranges?: [number, number][] | null): TextSegment[] {
    if (!text) return [];
    if (!ranges || !ranges.length) return [{ text, bold: false }];
    const sorted = [...ranges]
      .filter(r => r && r[1] > r[0])
      .sort((a, b) => a[0] - b[0]);
    if (!sorted.length) return [{ text, bold: false }];
    const segments: TextSegment[] = [];
    let last = 0;
    for (const [start, end] of sorted) {
      const s = Math.max(last, Math.min(start, text.length));
      const e = Math.max(s, Math.min(end, text.length));
      if (s > last) segments.push({ text: text.slice(last, s), bold: false });
      if (e > s) segments.push({ text: text.slice(s, e), bold: true });
      last = e;
    }
    if (last < text.length) segments.push({ text: text.slice(last), bold: false });
    return segments.length ? segments : [{ text, bold: false }];
  }

  // Construit les slides à partir de structured_content (ordre fidèle au cours).
  private buildSlidesFromStructuredContent(): void {
    if (!this.analysis) return;

    let current: CourseSlide | null = null;
    let lastChapterTitle = '';
    // Le TOUT PREMIER "chapter_title" du document peut être exactement le
    // titre du cours (ex. le gros titre de couverture d'un article/magazine,
    // détecté comme titre de section faute de mieux) : ce titre est déjà
    // affiché, CENTRÉ, sur la toute première diapositive "intro" (voir
    // `buildSlides`, juste au-dessus) -> le répéter comme titre de "chapitre"
    // créerait une diapositive redondante, quasi vide. On ne le neutralise
    // QUE s'il correspond EXACTEMENT au titre du cours (comparaison stricte,
    // sur ce premier titre seulement) : un vrai "Chapitre 1" distinct du
    // titre du cours continue de s'afficher normalement.
    let firstChapterTitleSeen = false;
    const courseTitle = (this.analysis.title || '').trim();

    const pushCurrent = () => {
      if (current && (current.blocks!.length || current.title)) {
        current.rows = this.buildRows(current.blocks || []);
        this.slides.push(current);
      }
    };

    const ensureSlide = () => {
      if (!current) {
        // Diapositive ouverte d'office pour du contenu qui précède tout
        // titre — typiquement le contenu de la page de garde, dont le titre
        // vient d'être écarté comme doublon du titre du cours. La nommer
        // « Introduction » faisait réapparaître, sous un autre nom, le
        // problème même que l'on corrige : le titre réel du cours relégué au
        // rang de contenu d'une diapositive intitulée « Introduction ».
        current = {
          title: courseTitle || 'Introduction', type: 'chapter', content: '',
          important_points: [], images: [], blocks: []
        };
      }
      // Page du PDF où commence la diapositive : sert à ouvrir directement la
      // bonne diapositive depuis une source citée par l'assistant.
      if (current.pageNumber == null && currentPage != null) {
        current.pageNumber = currentPage;
      }
      return current;
    };

    let currentPage: number | null = null;
    for (const b of this.analysis.structured_content) {
      currentPage = b.page ?? currentPage;
      const type = b.type;
      const text = (b.content || '').trim();
      const img = b.images && b.images.length ? b.images[0] : undefined;
      // Chaque bloc ajoute herite de la disposition d'origine calculee cote
      // service (rangee / colonne / largeur reelle), sans avoir a la repeter
      // sur chacun des points d'ajout.
      const addBlock = (blk: SlideBlock) => ensureSlide().blocks!.push({
        ...blk,
        layoutRow: b.layout_row ?? null,
        layoutCol: b.layout_col ?? null,
        layoutWidth: b.layout_width ?? null,
        layoutLeft: b.layout_left ?? null,
      });

      if (type === 'chapter_title') {
        const isCourseTitleDuplicate = !firstChapterTitleSeen && !!courseTitle && text === courseTitle;
        firstChapterTitleSeen = true;
        if (isCourseTitleDuplicate) {
          // Ne pas ouvrir de nouvelle diapositive pour ce doublon : le
          // contenu qui suit retombera naturellement dans une diapositive
          // "Introduction" via `ensureSlide()` dès le premier bloc réel.
          continue;
        }
        pushCurrent();
        lastChapterTitle = text;
        current = {
          title: text, type: 'chapter', content: '',
          important_points: [], images: [], blocks: [], pageNumber: currentPage ?? undefined
        };
      } else if (type === 'subchapter_title') {
        pushCurrent();
        current = {
          title: text, subtitle: lastChapterTitle, type: 'subchapter', content: '',
          important_points: [], images: [], blocks: [], pageNumber: currentPage ?? undefined
        };
      } else if (type === 'image') {
        if (img) addBlock({ kind: 'image', image: img });
      } else if (type === 'formula') {
        if (img) addBlock({ kind: 'formula', image: img });
      } else if (type === 'table') {
        // Un vrai tableau (grille détectée dans le PDF) est recadré en image
        // pour ne perdre aucune cellule ; repli sur le texte si aucune image
        // n'a pu être produite (ex. tableau purement textuel type "| a | b |").
        if (img) {
          addBlock({ kind: 'table', image: img, title: b.title });
        } else if (text) {
          addBlock({ kind: 'text', content: text });
        }
      } else if (type === 'box') {
        // Encadré (définition/exemple/remarque/attention) recadré en image :
        // le rôle est conservé dans le titre du bloc.
        if (img) addBlock({ kind: 'box', image: img, title: b.title });
      } else if (type === 'list') {
        // Le niveau d'imbrication (1 = puce principale, 2 = sous-puce…) est
        // préservé depuis le PDF pour respecter la hiérarchie visuelle des
        // listes imbriquées, au lieu de tout aplatir au même niveau.
        // Une puce NUMÉROTÉE ("1) …") garde son numéro dans le texte : pas de
        // repère visuel de puce générique superposé dans ce cas. `marker`
        // porte le glyphe RÉEL du PDF (■ ▪ • – — …) quand il y en a un.
        addBlock({
          kind: 'list', content: text, indentLevel: b.indent_level || 1, isBold: !!b.is_bold,
          isNumbered: /^\d+[).]/.test(text), marker: b.marker || null,
          segments: this.segmentsFromRanges(text, b.bold_ranges),
        });
      } else if (type === 'definition') {
        if (img) {
          // Vrai encadré du PDF (recadré en image) : affiché tel quel.
          addBlock({ kind: 'box', image: img, title: b.title });
        } else {
          // « Définition » devinée par l'analyse à partir d'un mot de la ligne (« Maven - Définition
          // et Cycle de Build ») : ce n'est pas un encadré du cours. Plus de cadre rouge : la ligne
          // est affichée comme dans le document (puce de liste ou texte normal).
          const bullet = /^\s*([-•▪■●◦–—*+])\s+/.exec(text);
          if (bullet) {
            const item = text.slice(bullet[0].length);
            addBlock({
              kind: 'list', content: item, indentLevel: b.indent_level || 1, isBold: !!b.is_bold,
              isNumbered: false, marker: '•',
              segments: this.segmentsFromRanges(item, []),
            });
          } else {
            addBlock({
              kind: 'text', content: text, isBold: !!b.is_bold,
              segments: this.segmentsFromRanges(text, b.bold_ranges),
            });
          }
        }
      } else if (type === 'example') {
        if (img) {
          addBlock({ kind: 'box', image: img, title: b.title });
        } else {
          addBlock({
            kind: 'example', content: text, title: b.title, isBold: !!b.is_bold,
            segments: this.segmentsFromRanges(text, b.bold_ranges),
          });
        }
      } else if (text) {
        addBlock({
          kind: 'text', content: text, isBold: !!b.is_bold,
          segments: this.segmentsFromRanges(text, b.bold_ranges),
        });
      }
    }
    pushCurrent();
  }

  // Repli : slides à partir des chapitres (contenu + galerie d'images).
  private buildSlidesFromChapters(): void {
    if (!this.analysis) return;
    this.analysis.chapters.forEach((chapter) => {
      this.slides.push({
        title: chapter.title,
        type: 'chapter',
        content: chapter.content,
        important_points: chapter.important_points,
        images: chapter.images || []
      });
      if (chapter.subchapters && chapter.subchapters.length) {
        chapter.subchapters.forEach((sub) => {
          this.slides.push({
            title: sub.title,
            subtitle: chapter.title,
            type: 'subchapter',
            content: sub.content,
            important_points: sub.important_points,
            images: sub.images || []
          });
        });
      }
    });
  }

  prevSlide(): void {
    this.goToSlide(this.currentSlideIndex - 1);
  }

  nextSlide(): void {
    this.goToSlide(this.currentSlideIndex + 1);
  }

  goToSlide(index: number): void {
    if (index >= 0 && index < this.slides.length) {
      const quiz = this.quizIndex;
      // Pendant le quiz, impossible de revenir aux diapositives.
      if (this.quizInProgress && index !== quiz) {
        this.flashQuizNotice('Pendant le quiz, tu ne peux pas revenir aux diapositives. Termine le quiz d\'abord.');
        return;
      }
      // Avant d'entrer dans le quiz : fenêtre de confirmation.
      if (quiz >= 0 && index === quiz && index !== this.currentSlideIndex && !this.quizInProgress && !this.quizFinished) {
        this.showQuizConfirm = true;
        return;
      }
      const changed = index !== this.currentSlideIndex;
      this.currentSlideIndex = index;
      if (changed) {
        this.resumedAtSlide = null;
        this.trackSlide();
        this.scheduleProgressSave();
        this.revealActiveChapter();
      }
    }
  }

  /** Recommencer la lecture depuis la première page. */
  restartCourse(): void {
    this.resumedAtSlide = null;
    this.goToSlide(0);
  }

  /**
   * Accès direct à une page : l'apprenant tape un numéro (1 à N) au lieu de
   * cliquer sur « Suivant » / « Précédent » page après page.
   */
  jumpToPage(value: string | number): void {
    const page = Math.round(Number(value));
    if (!Number.isFinite(page)) { return; }
    const clamped = Math.min(Math.max(page, 1), this.slides.length);
    this.goToSlide(clamped - 1);
  }

  /** Libellé d'une diapositive dans le sommaire. */
  slideLabel(slide: CourseSlide, index: number): string {
    const prefix = slide.type === 'subchapter' ? '\u00a0\u00a0\u00a0↳ ' : '';
    const title = slide.type === 'intro' ? 'Page de titre' : (slide.title || 'Sans titre');
    const short = title.length > 70 ? title.slice(0, 69) + '…' : title;
    return `${index + 1}. ${prefix}${short}`;
  }

  /** Flèches gauche/droite du clavier pour tourner les pages des slides. */
  @HostListener('document:keydown', ['$event'])
  onKeydown(event: KeyboardEvent): void {
    if (this.activeTab !== 'slides' || !this.slides.length) { return; }
    const target = event.target as HTMLElement | null;
    const tag = (target?.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea' || tag === 'select' || target?.isContentEditable) { return; }
    if (event.key === 'ArrowRight') {
      this.nextSlide();
      event.preventDefault();
    } else if (event.key === 'ArrowLeft') {
      this.prevSlide();
      event.preventDefault();
    }
  }

  /** Ouvre la diapositive qui contient la page citée par l'assistant. */
  openSourcePage(page?: number | null): void {
    if (page == null || !this.slides.length) { return; }
    let target = -1;
    this.slides.forEach((slide, idx) => {
      if (slide.pageNumber != null && slide.pageNumber <= page) { target = idx; }
    });
    if (target < 0) { return; }
    this.activeTab = 'slides';
    this.goToSlide(target);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  /** Vrai si au moins une diapositive porte son numéro de page d'origine. */
  get hasPageNumbers(): boolean {
    return this.slides.some((s) => s.pageNumber != null);
  }

  search(): void {
    if (!this.courseId || !this.analysis || this.searchQuery.trim().length < 2) {
      return;
    }

    this.searching = true;
    this.courseAiService.search(this.courseId, this.searchQuery.trim()).pipe(
      finalize(() => (this.searching = false))
    ).subscribe({
      next: response => (this.searchResponse = response),
      error: () => (this.error = 'La recherche avancée est indisponible pour ce cours.')
    });
  }

  // ────────────────────────────────────────────────────────────────────
  // ASSISTANT IA : conversation persistante
  // ────────────────────────────────────────────────────────────────────

  /** Question de démarrage proposée quand la conversation est vide. */
  get suggestedQuestions(): string[] {
    const concepts = (this.analysis?.important_concepts || []).filter((c) => c && c.length <= 40);
    const picks = concepts.slice(0, 3).map((c) => `C'est quoi ${c} ?`);
    return picks.length ? picks : ['Quel est le sujet principal de ce cours ?'];
  }

  askSuggestion(text: string): void {
    this.question = text;
    this.ask();
  }

  ask(): void {
    const question = this.question.trim();
    if (!this.courseId || !this.analysis || question.length < 3 || this.asking) {
      return;
    }

    // La question est ajoutée à la conversation tout de suite : les échanges
    // précédents restent affichés au-dessus.
    const turn: ChatTurn = { question, status: 'pending', sources: [], askedAt: Date.now() };
    this.chat = [...this.chat, turn];
    this.question = '';
    this.asking = true;
    this.scrollChatToEnd();

    // Agent conversationnel (LangGraph), limité à ce cours : il se souvient de la conversation
    // (threadId) ; la réponse s'affiche pendant sa rédaction, puis la réponse vérifiée la remplace.
    this.courseAiService.agentStream(question, this.agentThread(), this.courseId, (event) => this.onStreamEvent(turn, event))
      .catch(() => {
        if (turn.status !== 'done') { this.setChatError(turn); }
      }).finally(() => {
      this.asking = false;
      this.chat = [...this.chat];
      this.saveChat();
      this.scrollChatToEnd();
    });
  }

  /** Un événement de la réponse en direct (voir CourseAiService.askStream). */
  private onStreamEvent(turn: ChatTurn, event: ChatStreamEvent): void {
    switch (event.type) {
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
        this.scrollChatToEnd();
        break;
      case 'drop':
        turn.draft = '';     // ligne non fondée sur le cours : retirée
        break;
      case 'final':
        this.applyAnswer(turn, {
          course_id: '',
          question: turn.question,
          answer: event.answer || '',
          sources: event.sources || []
        });
        turn.failed = event.mode === 'failed';
        break;
      case 'error':
        this.setChatError(turn);
        break;
      default:
        break;
    }
  }

  /** Réponse finale vérifiée : remplace le texte affiché pendant la rédaction. */
  private applyAnswer(turn: ChatTurn, response: AskResponse): void {
    turn.status = 'done';
    turn.answer = response.answer;
    turn.parts = this.formatAnswer(response.answer);
    turn.sources = response.sources || [];
    turn.lines = undefined;
    turn.draft = undefined;
    this.chat = [...this.chat];
  }

  private setChatError(turn: ChatTurn): void {
    turn.status = 'error';
    turn.answer = "L'assistant est indisponible pour le moment. Réessaie dans un instant.";
    turn.draft = undefined;
    this.chat = [...this.chat];
  }

  /** Ligne en cours d'écriture : une ligne de liste « - … » s'affiche avec sa puce. */
  draftText(draft: string): string {
    return draft.replace(/^[-*•]\s*/, '• ');
  }

  /** Repose une question restée sans réponse (erreur réseau…). */
  retry(turn: ChatTurn): void {
    this.chat = this.chat.filter((t) => t !== turn);
    this.question = turn.question;
    this.ask();
  }

  /** Nouvelle conversation : l'agent repart d'une mémoire vide. */
  clearChat(): void {
    this.chat = [];
    this.saveChat();
    this.agentThread(true);
  }

  /** Conversation de l'agent pour ce cours (sa mémoire), gardée pendant la session du navigateur. */
  private agentThread(renew = false): string {
    const key = `wifak-agent-thread-${this.courseId}`;
    try {
      const saved = sessionStorage.getItem(key);
      if (!renew && saved && /^[A-Za-z0-9_-]{6,64}$/.test(saved)) { return saved; }
      const id = CourseAiService.newThreadId();
      sessionStorage.setItem(key, id);
      return id;
    } catch {
      return CourseAiService.newThreadId();
    }
  }

  trackByTurn(_: number, turn: ChatTurn): number {
    return turn.askedAt;
  }

  /**
   * Met en forme la réponse : les lignes commençant par « * », « - » ou « • »
   * deviennent une vraie liste à puces, le reste reste en paragraphes.
   */
  private formatAnswer(answer: string): AnswerPart[] {
    const text = (answer || '').replace(/\r/g, '');
    // Puces collées sur une même ligne (« … : * a * b ») : on les sépare,
    // seulement s'il y en a plusieurs (un « a * b » isolé reste intact).
    const inlineBullets = (text.match(/\s\*\s+\S/g) || []).length >= 2;
    const lines = (inlineBullets ? text.replace(/\s+\*\s+(?=\S)/g, '\n* ') : text)
      .split('\n')
      .map((l) => l.trim())
      .filter((l) => l.length);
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
    return parts.length ? parts : [{ kind: 'p', text }];
  }

  private scrollChatToEnd(): void {
    setTimeout(() => this.chatEnd?.nativeElement.scrollIntoView({ behavior: 'smooth', block: 'end' }), 60);
  }

  private chatKey(): string {
    return `wifak-assistant-chat-${this.courseId}`;
  }

  private saveChat(): void {
    try {
      const done = this.chat.filter((t) => t.status === 'done' || t.status === 'error');
      sessionStorage.setItem(this.chatKey(), JSON.stringify(done.slice(-50)));
    } catch {
      // Stockage indisponible (navigation privée…) : la conversation reste en mémoire.
    }
  }

  private restoreChat(): ChatTurn[] {
    try {
      const raw = sessionStorage.getItem(this.chatKey());
      const turns = raw ? JSON.parse(raw) as ChatTurn[] : [];
      return Array.isArray(turns)
        ? turns.filter((t) => t && t.question && (t.status === 'done' || t.status === 'error'))
        : [];
    } catch {
      return [];
    }
  }

  // ────────────────────────────────────────────────────────────────────
  // AVIS DE FIN DE COURS
  // ────────────────────────────────────────────────────────────────────

  get myReview(): CourseReview | null {
    return this.reviewSummary?.myReview || null;
  }

  /** Avis des autres apprenants (le sien est affiché à part). */
  get otherReviews(): CourseReview[] {
    const mine = this.myReview?.id;
    return (this.reviewSummary?.reviews || []).filter((r) => r.id !== mine).slice(0, 6);
  }

  get ratingLabel(): string {
    const labels = ['', 'Décevant', 'Moyen', 'Bien', 'Très bien', 'Excellent'];
    return labels[this.hoverRating || this.reviewRating] || 'Choisis une note';
  }

  startEditReview(): void {
    this.reviewRating = this.myReview?.rating || 0;
    this.reviewComment = this.myReview?.comment || '';
    this.reviewSaved = false;
    this.editingReview = true;
  }

  cancelEditReview(): void {
    this.editingReview = false;
    this.reviewError = '';
  }

  submitReview(): void {
    if (!this.courseId || !this.reviewRating || this.savingReview) { return; }
    this.savingReview = true;
    this.reviewError = '';
    this.courseReviewService.submitReview(this.courseId, this.reviewRating, this.reviewComment.trim()).pipe(
      finalize(() => (this.savingReview = false))
    ).subscribe({
      next: (summary) => {
        const firstReview = !this.reviewSummary?.myReview;
        this.reviewSummary = summary;
        this.editingReview = false;
        this.reviewSaved = true;
        if (firstReview) {
          this.pointsService.showGain(15, 'Merci pour ton avis !');
        }
      },
      error: () => (this.reviewError = "Impossible d'enregistrer ton avis pour le moment.")
    });
  }

  private loadReviews(): void {
    if (!this.courseId) { return; }
    this.courseReviewService.getReviews(this.courseId).subscribe({
      next: (summary) => (this.reviewSummary = summary),
      error: () => (this.reviewSummary = null)
    });
  }

  // ────────────────────────────────────────────────────────────────────
  // SUIVI DE LECTURE (page « Progress »)
  // ────────────────────────────────────────────────────────────────────

  // ────────────────────────────────────────────────────────────────────
  // LECTEUR DE COURS (onglet « Lecture du cours »)
  // ────────────────────────────────────────────────────────────────────

  /** Positions des diapositives de contenu (hors titre, quiz et avis). */
  private get contentSlideIndexes(): number[] {
    return this.slides
      .map((s, i) => ({ s, i }))
      .filter((x) => x.s.type === 'chapter' || x.s.type === 'subchapter')
      .map((x) => x.i);
  }

  /**
   * La section lue dans le lecteur fait avancer la MÊME progression que les
   * diapositives (position équivalente dans le cours), pour que la page
   * « Progress », la reprise de lecture et le suivi d'engagement restent
   * cohérents quel que soit le mode de lecture.
   */
  onReaderSection(pos: ReaderPosition): void {
    if (this.quizInProgress || !this.slides.length) { return; }
    const content = this.contentSlideIndexes;
    if (!content.length) { return; }
    const fraction = pos.total > 1 ? pos.index / (pos.total - 1) : 1;
    const target = content[Math.min(content.length - 1, Math.round(fraction * (content.length - 1)))];
    if (target !== this.currentSlideIndex) {
      this.currentSlideIndex = target;
      this.resumedAtSlide = null;
      this.trackSlide();
      this.scheduleProgressSave();
    }
  }

  /** Reprise de lecture dans le lecteur : position (0 à 1) de la dernière page vue. */
  get readerStartFraction(): number {
    const content = this.contentSlideIndexes;
    const at = content.indexOf(this.currentSlideIndex);
    return at > 0 && content.length > 1 ? at / (content.length - 1) : 0;
  }

  /** Fin du support : on passe au quiz (avec la confirmation habituelle). */
  openQuizFromReader(): void {
    this.activeTab = 'slides';
    const quiz = this.quizIndex;
    if (quiz >= 0) { this.goToSlide(quiz); }
  }

  /** Pourcentage du cours parcouru (page la plus avancée atteinte). */
  get readingPercent(): number {
    if (!this.slides.length) { return 0; }
    const reached = Math.max(this.currentSlideIndex, this.myProgress?.maxSlideIndex ?? -1);
    return Math.round(((reached + 1) / this.slides.length) * 100);
  }

  /**
   * Après le chargement du cours : récupère la progression enregistrée et
   * reprend la lecture à la dernière page consultée (sauf cours terminé).
   */
  private loadProgress(): void {
    if (!this.courseId) { return; }
    this.learningProgressService.getCourseProgress(this.courseId).subscribe({
      next: (progress) => {
        this.myProgress = progress;
        // Quiz commencé lors d'une visite précédente puis page quittée sans le terminer :
        // il est terminé maintenant, avec la note obtenue à ce moment-là.
        if (progress?.quizStartedAt && !progress?.quizFinishedAt && this.courseId) {
          this.learningProgressService.finishQuiz(this.courseId, 'QUITTE', {}).subscribe({
            next: (p) => (this.myProgress = p),
            error: () => undefined
          });
        }
        // Réponses déjà données au quiz lors d'une visite précédente.
        if (progress?.quizAnswers) {
          Object.keys(progress.quizAnswers).forEach((key) => {
            this.selectedAnswers[Number(key)] = progress.quizAnswers![key];
          });
        }
        const last = progress?.lastSlideIndex ?? 0;
        if (this.route.snapshot.queryParamMap.get('page') === 'avis') {
          // Lien « Donner mon avis » de la page Progress : directement à la fin.
          this.currentSlideIndex = this.slides.length - 1;
        } else if (progress && !progress.completed && last > 0 && last < this.slides.length - 1) {
          this.currentSlideIndex = last;
          this.resumedAtSlide = last;
        }
        this.openRequestedPage();
        this.progressLoaded = true;
        this.startTracking();
        this.saveProgress(); // enregistre la visite (inscription automatique)
      },
      error: () => {
        this.openRequestedPage();
        this.progressLoaded = true;
        this.startTracking();
        this.saveProgress();
      }
    });
  }

  /**
   * Lien « Page N » d'une source de l'assistant du catalogue (…/ai?src=N) :
   * ouvre directement la diapositive qui contient cette page du cours.
   */
  private openRequestedPage(): void {
    const page = Number(this.route.snapshot.queryParamMap.get('src'));
    if (Number.isInteger(page) && page > 0) {
      this.openSourcePage(page);
    }
  }

  /**
   * Traces de navigation (module « engagement ») : le cours est ouvert, puis chaque
   * changement de diapositive est enregistré avec son nombre de mots (temps de lecture attendu).
   */
  private startTracking(): void {
    if (!this.courseId || !this.slides.length || this.trackingStarted) { return; }
    this.trackingStarted = true;
    this.tracker.startCourse(this.courseId, this.slides.length);
    this.trackSlide();
  }

  private trackSlide(): void {
    if (!this.trackingStarted) { return; }
    const slide = this.slides[this.currentSlideIndex];
    if (slide) {
      this.tracker.slide(this.currentSlideIndex, this.slideWords(slide), slide.type);
    }
  }

  /** Nombre de mots affichés sur une diapositive (texte, blocs et points importants). */
  private slideWords(slide: CourseSlide): number {
    const parts = [slide.title, slide.content, ...(slide.important_points || []),
      ...(slide.blocks || []).map((b) => `${b.title || ''} ${b.content || ''}`)];
    return parts.join(' ').split(/\s+/).filter((w) => /[A-Za-z\u00C0-\u024F0-9]/.test(w)).length;
  }

  /** Regroupe les changements de page rapprochés en un seul envoi. */
  private scheduleProgressSave(): void {
    if (this.progressSaveTimer) { clearTimeout(this.progressSaveTimer); }
    this.progressSaveTimer = setTimeout(() => this.saveProgress(), 1200);
  }

  private saveProgress(): void {
    if (!this.courseId || !this.progressLoaded || !this.slides.length) { return; }
    const now = Date.now();
    // Le temps n'est compté que si l'onglet est visible (pas d'onglet oublié).
    const visible = typeof document === 'undefined' || document.visibilityState !== 'hidden';
    const seconds = visible ? Math.min((now - this.lastProgressSentAt) / 1000, 120) : 0;
    this.lastProgressSentAt = now;
    this.learningProgressService
      .saveCourseProgress(this.courseId, this.currentSlideIndex, this.slides.length, seconds)
      .subscribe({
        next: (progress) => {
          this.myProgress = progress;
          this.announcePoints(progress);
        },
        error: () => { /* hors ligne : on réessaiera au prochain changement de page */ }
      });
  }

  /** Une réponse choisie est définitive : impossible de la modifier ensuite. */
  chooseAnswer(index: number, option: string): void {
    if (!this.quizInProgress || this.isAnswered(index)) {
      return;
    }
    this.selectedAnswers[index] = option;
    this.tracker.quizAnswer(this.currentSlideIndex, index, this.isCorrect(index, option));
    if (this.quizAnsweredCount >= this.quizTotal) {
      this.finishQuiz('TERMINE');          // toutes les questions ont une réponse : le quiz est fini
    } else {
      this.scheduleQuizSave();
    }
  }

  // ────────────────────────────────────────────────────────────────────
  // QUIZ SURVEILLÉ
  // ────────────────────────────────────────────────────────────────────

  /** Position de la diapositive du quiz (-1 si le cours n'a pas de quiz). */
  get quizIndex(): number {
    return this.slides.findIndex((s) => s.type === 'quiz');
  }

  get quizTotal(): number {
    return this.analysis?.quiz?.length || this.myProgress?.quizTotal || 0;
  }

  get quizFinished(): boolean {
    return this.localQuizFinished || !!this.myProgress?.quizFinishedAt;
  }

  get quizEndReason(): QuizEndReason | null {
    return this.localEndReason || this.myProgress?.quizEndReason || null;
  }

  get quizAnsweredCount(): number {
    return Object.keys(this.selectedAnswers).length;
  }

  get quizCorrectCount(): number {
    return Object.keys(this.selectedAnswers)
      .filter((k) => this.isCorrect(Number(k), this.selectedAnswers[Number(k)])).length;
  }

  /** Note du quiz : bonnes réponses / nombre total de questions (sans réponse = fausse). */
  get quizScorePercent(): number {
    return this.quizTotal ? Math.round((100 * this.quizCorrectCount) / this.quizTotal) : 0;
  }

  get quizEndMessage(): string {
    switch (this.quizEndReason) {
      case 'ONGLET': return "Le quiz s'est terminé parce que tu as quitté l'onglet du quiz.";
      case 'QUITTE': return "Le quiz s'est terminé parce que tu as quitté la page.";
      default: return this.quizAnsweredCount >= this.quizTotal
        ? 'Tu as répondu à toutes les questions.'
        : 'Tu as terminé le quiz avant la fin : les questions sans réponse comptent comme fausses.';
    }
  }

  /** Bouton « Commencer le quiz » de la diapositive du quiz. */
  requestStartQuiz(): void {
    if (!this.quizInProgress && !this.quizFinished) { this.showQuizConfirm = true; }
  }

  cancelStartQuiz(): void {
    this.showQuizConfirm = false;
  }

  confirmStartQuiz(): void {
    if (!this.courseId || this.startingQuiz) { return; }
    this.startingQuiz = true;
    this.learningProgressService.startQuiz(this.courseId).pipe(
      finalize(() => (this.startingQuiz = false))
    ).subscribe({
      next: (progress) => {
        this.myProgress = progress;
        this.showQuizConfirm = false;
        if (progress.quizFinishedAt) {         // déjà passé : on affiche le résultat
          this.enterQuizSlide();
          return;
        }
        this.quizInProgress = true;
        this.quizLock.set(true);
        this.activeTab = 'slides';
        this.enterQuizSlide();
        this.tracker.quizStart(this.quizIndex, this.quizTotal);
      },
      error: () => {
        this.showQuizConfirm = false;
        this.flashQuizNotice('Impossible de démarrer le quiz pour le moment. Réessaie dans un instant.');
      }
    });
  }

  /** Bouton « Terminer le quiz » : fenêtre de confirmation s'il reste des questions. */
  requestFinishQuiz(): void {
    if (!this.quizInProgress) { return; }
    if (this.quizAnsweredCount >= this.quizTotal) {
      this.finishQuiz('TERMINE');
    } else {
      this.showQuizFinishConfirm = true;
    }
  }

  /**
   * Fin définitive du quiz. `unload` : la page se ferme ou l'onglet est quitté,
   * la requête part en « keepalive » pour arriver même si la page disparaît.
   */
  finishQuiz(reason: QuizEndReason, unload = false): void {
    if (!this.quizInProgress || this.finishingQuiz || !this.courseId) { return; }
    this.finishingQuiz = true;
    this.quizInProgress = false;
    this.localQuizFinished = true;
    this.localEndReason = reason;
    this.showQuizFinishConfirm = false;
    this.quizLock.set(false);
    if (this.quizSaveTimer) {
      clearTimeout(this.quizSaveTimer);
      this.quizSaveTimer = undefined;
    }
    this.tracker.quizEnd(this.quizIndex, reason, this.quizAnsweredCount, this.quizCorrectCount, this.quizTotal);
    if (unload) {
      this.learningProgressService.finishQuizOnUnload(this.courseId, reason, this.answersPayload(), this.authService.getToken());
      this.finishingQuiz = false;
      return;
    }
    this.learningProgressService.finishQuiz(this.courseId, reason, this.answersPayload()).pipe(
      finalize(() => (this.finishingQuiz = false))
    ).subscribe({
      next: (progress) => {
        this.myProgress = progress;
        this.announcePoints(progress);
      },
      error: () => { /* la fin est aussi enregistrée dans les traces (quiz_end) */ }
    });
  }

  /** Changer d'onglet (ou fermer l'onglet) pendant le quiz le termine. */
  @HostListener('document:visibilitychange')
  onVisibilityChange(): void {
    if (typeof document === 'undefined') { return; }
    if (document.visibilityState === 'hidden' && this.quizInProgress) {
      this.finishQuiz('ONGLET', true);
    } else if (document.visibilityState === 'visible' && this.localQuizFinished && !this.myProgress?.quizFinishedAt) {
      this.refreshProgress();                 // récupère la note enregistrée par le serveur
    }
  }

  @HostListener('window:pagehide')
  onPageHide(): void {
    if (this.quizInProgress) { this.finishQuiz('QUITTE', true); }
  }

  private enterQuizSlide(): void {
    const q = this.quizIndex;
    if (q < 0) { return; }
    const changed = q !== this.currentSlideIndex;
    this.currentSlideIndex = q;
    if (changed) {
      this.resumedAtSlide = null;
      this.trackSlide();
      this.scheduleProgressSave();
      this.revealActiveChapter();
    }
  }

  private answersPayload(): { [index: string]: string } {
    const answers: { [index: string]: string } = {};
    Object.keys(this.selectedAnswers).forEach((key) => (answers[key] = this.selectedAnswers[Number(key)]));
    return answers;
  }

  private refreshProgress(): void {
    if (!this.courseId) { return; }
    this.learningProgressService.getCourseProgress(this.courseId).subscribe({
      next: (progress) => { if (progress) { this.myProgress = progress; } },
      error: () => undefined
    });
  }

  private flashQuizNotice(message: string): void {
    this.quizNotice = message;
    if (this.quizNoticeTimer) { clearTimeout(this.quizNoticeTimer); }
    this.quizNoticeTimer = setTimeout(() => (this.quizNotice = ''), 4000);
  }

  isAnswered(index: number): boolean {
    return !!this.selectedAnswers[index];
  }

  /**
   * Envoie les réponses au quiz (regroupées) : elles alimentent le détail du
   * cours dans le backoffice (score de chaque apprenant, réussite par question).
   */
  private scheduleQuizSave(): void {
    if (this.quizSaveTimer) { clearTimeout(this.quizSaveTimer); }
    this.quizSaveTimer = setTimeout(() => this.saveQuizAnswers(), 800);
  }

  private saveQuizAnswers(): void {
    if (!this.courseId) { return; }
    const answers = this.answersPayload();
    this.learningProgressService.saveQuizAnswers(this.courseId, answers).subscribe({
      next: (progress) => {
        this.myProgress = progress;
        this.announcePoints(progress);
      },
      error: () => { /* réessayé à la prochaine réponse */ }
    });
  }

  isCorrect(index: number, option: string): boolean {
    return this.analysis?.quiz[index]?.correct_answer === option;
  }

  trackByIndex(index: number): number {
    return index;
  }

  // Helper to build full Image url from Python Static Storage
  getImageUrl(path: string): string {
    return `http://127.0.0.1:8001/${path}`;
  }

  /** Affiche les points gagnés par la dernière action (page, quiz…). */
  private announcePoints(progress: CourseProgress): void {
    const earned = progress.pointsEarned || 0;
    if (earned <= 0) { return; }
    const label = progress.completed && earned >= 50
      ? 'Cours terminé, bravo !'
      : (Object.keys(progress.quizAnswers || {}).length ? 'Bonne réponse au quiz' : 'Nouveau cours commencé');
    this.pointsService.showGain(earned, label);
  }

  /** Vrai si le cours n'est pas encore publié (aperçu réservé au backoffice). */
  previewOnly = false;

  private loadPublishedAnalysis(courseId: number): void {
    this.loading = true;
    this.error = '';
    // Seuls les cours validés par un administrateur (PUBLISHED) sont ouverts
    // aux apprenants ; les formateurs/administrateurs peuvent les prévisualiser.
    this.courseAiService.getPublication(courseId).subscribe({
      next: (publication) => {
        if (publication.status === 'PUBLISHED') {
          this.fetchAnalysis(courseId);
        } else if (this.authService.hasBackofficeAccess() || publication.canReview || publication.canSubmit) {
          this.previewOnly = true;
          this.fetchAnalysis(courseId);
        } else {
          this.loading = false;
          this.error = "Ce cours n'est pas encore publié. Il sera disponible dès qu'il aura été validé.";
        }
      },
      error: () => this.fetchAnalysis(courseId)
    });
  }

  private fetchAnalysis(courseId: number): void {
    this.courseAiService.getCourseAnalysis(courseId).pipe(
      finalize(() => (this.loading = false))
    ).subscribe({
      next: record => {
        this.analysis = record.analysis;
        this.buildSlides();
        this.currentSlideIndex = 0;
        this.activeTab = 'slides';
        this.lastProgressSentAt = Date.now();
        this.loadProgress();
      },
      error: () => {
        this.error = 'Aucune analyse IA publiée pour ce cours. Importez un PDF depuis le studio du cours dans le backoffice.';
      }
    });
  }
}
