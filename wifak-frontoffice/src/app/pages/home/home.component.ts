import { Component, OnInit } from '@angular/core';
import { AuthService } from '../../services/auth.service';
import { PointsService, PointsSummary } from '../../services/points.service';
import { CourseProgress, LearningProgressService } from '../../services/learning-progress.service';
import { CommunityService, HighlightCourse, Highlights, NewsItem } from '../../services/community.service';
import { CourseAiService, PublishedCourseLite } from '../../services/course-ai.service';
import { coursePhoto } from '../../services/course-photo';

/** Un livre de l'étagère « Ma bibliothèque » : un cours publié, avec la progression de l'apprenant. */
export interface ShelfBook {
  id: number;
  title: string;
  category: string;
  mandatory: boolean;
  video: boolean;
  deadline: string | null;
  progress: number | null;     // null : jamais ouvert
  completed: boolean;
  height: number;              // hauteur du dos (px)
  width: number;               // épaisseur du dos (px)
}

/** Un nœud du système orbital du héros : un cours en cours, ou un raccourci du site. */
export interface OrbitNode {
  icon: string;
  tip: string;
  link: (string | number)[];
  accent: boolean;
}

/** Libellés français des codes de catégorie du backoffice. */
const CATEGORY_LABELS: { [code: string]: string } = {
  COMPLIANCE: 'Conformité', RISK: 'Risques', AML_KYC: 'LBA / KYC', CREDIT: 'Crédit',
  CUSTOMER_SERVICE: 'Relation client', IT_SECURITY: 'Sécurité informatique', OTHER: 'Autre'
};

@Component({
  selector: 'app-home',
  templateUrl: './home.component.html',
  styleUrls: ['./home.component.scss']
})
export class HomeComponent implements OnInit {
  today = '';
  firstName = '';
  points: PointsSummary | null = null;
  progress: CourseProgress[] = [];
  animated = false;
  // « À la une » : nouveautés, informations importantes et 6 meilleurs cours.
  highlights: Highlights | null = null;
  // Cours publiés (pour l'étagère : obligatoire, vidéo, date limite)
  published: PublishedCourseLite[] = [];
  shelf: ShelfBook[] = [];
  orbitNodes: OrbitNode[] = [];
  selectedBook: ShelfBook | null = null;
  readonly mark = 'assets/images/mark-t.png';

  // Défi du jour : question fixe, corrigée sur place (aucun point n'est attribué ici).
  readonly challenge = {
    question: 'Selon Bâle III, quel est le ratio minimum de fonds propres de base de catégorie 1 (CET1) exigé des banques ?',
    options: ['3,5 %', '4,5 %', '6,0 %', '8,0 %'],
    answer: 1,
    explanation: 'Bâle III fixe le ratio CET1 minimum à 4,5 % des actifs pondérés par les risques, hors coussins de conservation et contracycliques.'
  };
  challengePick: number | null = null;

  constructor(
    private authService: AuthService,
    private pointsService: PointsService,
    private learningProgressService: LearningProgressService,
    private communityService: CommunityService,
    private courseAiService: CourseAiService
  ) {}

  ngOnInit(): void {
    this.today = new Date().toLocaleDateString('fr-FR', {
      weekday: 'long', day: '2-digit', month: 'long', year: 'numeric'
    }).toUpperCase();
    const name = (this.authService.getCurrentUser()?.fullName || '').trim();
    this.firstName = name.split(/\s+/)[0] || 'à vous';

    this.pointsService.summary$.subscribe((summary) => {
      if (summary) {
        this.points = summary;
      }
    });
    // Visite du jour (si elle n'a pas encore été comptée) puis total à jour.
    this.pointsService.recordDailyVisit();
    this.pointsService.refresh().subscribe({ error: () => undefined });

    this.learningProgressService.getMyProgress().subscribe({
      next: (items) => { this.progress = items; this.buildShelf(); },
      error: () => { this.progress = []; this.buildShelf(); }
    });
    this.courseAiService.getPublishedCourses().subscribe({
      next: (courses) => { this.published = courses; this.buildShelf(); },
      error: () => { this.published = []; this.buildShelf(); }
    });
    this.communityService.getHighlights().subscribe({
      next: (highlights) => (this.highlights = highlights),
      error: () => (this.highlights = null)
    });
    setTimeout(() => (this.animated = true), 300);
  }

  // ── Héros ──

  get greeting(): string {
    const hour = new Date().getHours();
    return hour < 18 ? 'Bonjour' : 'Bonsoir';
  }

  get completedCount(): number {
    return this.progress.filter((p) => p.completed).length;
  }

  get inProgressCount(): number {
    return this.progress.filter((p) => !p.completed).length;
  }

  /** Dernier cours ouvert et non terminé : proposé en « Reprendre ». */
  get resumeCourse(): CourseProgress | null {
    return this.progress.find((p) => !p.completed) || null;
  }

  /** Progression moyenne des cours ouverts (anneau du logo). */
  get globalProgress(): number {
    if (!this.progress.length) { return 0; }
    const sum = this.progress.reduce((s, p) => s + (p.completed ? 100 : p.progress || 0), 0);
    return Math.round(sum / this.progress.length);
  }

  /** Cours obligatoires publiés que l'apprenant n'a pas encore terminés. */
  get mandatoryLeft(): number {
    const done = new Set(this.progress.filter((p) => p.completed).map((p) => p.courseId));
    return this.published.filter((c) => c.mandatory && !done.has(c.id)).length;
  }

  /** Points restants avant le niveau suivant. */
  get pointsToNext(): number | null {
    if (!this.points || this.points.level.nextMin === null || this.points.level.nextMin === undefined) {
      return null;
    }
    return Math.max(0, this.points.level.nextMin - this.points.total);
  }

  /** Circonférence de l'anneau de progression (r = 162 dans un viewBox de 340). */
  readonly ringLength = 2 * Math.PI * 162;

  get ringOffset(): number {
    return this.ringLength - (this.animated ? this.ringLength * this.globalProgress / 100 : 0);
  }

  /** 6 nœuds : les cours en cours d'abord, puis des raccourcis vers le site. */
  private buildOrbit(): OrbitNode[] {
    const courses: OrbitNode[] = this.progress.filter((p) => !p.completed).slice(0, 6).map((p) => ({
      icon: this.categoryIcon(p.courseCategory, this.isVideo(p.courseId)),
      tip: `${p.courseTitle} · ${p.progress} %`,
      link: ['/frontoffice/courses', p.courseId, 'ai'],
      accent: this.isMandatory(p.courseId)
    }));
    const shortcuts: OrbitNode[] = [
      { icon: 'fa-book-open', tip: 'Catalogue des cours', link: ['/frontoffice/courses'], accent: false },
      { icon: 'fa-circle-play', tip: 'Vidéos', link: ['/frontoffice/videos'], accent: false },
      { icon: 'fa-award', tip: `${this.completedCount} cours terminé${this.completedCount > 1 ? 's' : ''}`, link: ['/frontoffice/progress'], accent: true },
      { icon: 'fa-chart-line', tip: 'Ma progression', link: ['/frontoffice/progress'], accent: false },
      { icon: 'fa-user-group', tip: 'Communauté', link: ['/frontoffice/community'], accent: false },
      { icon: 'fa-user', tip: 'Mon profil', link: ['/frontoffice/profile'], accent: true }
    ];
    return [...courses, ...shortcuts].slice(0, 6);
  }

  // ── Chiffres (mini-graphiques calculés à partir des données réelles) ──

  get mandatoryPublished(): number {
    return this.published.filter((c) => c.mandatory).length;
  }

  /** Points cumulés au fil des derniers gains (null s'il y a moins de 2 gains). */
  get pointsSpark(): string | null {
    const entries = [...(this.points?.recent || [])]
      .filter((e) => !!e.createdAt)
      .sort((a, b) => a.createdAt.localeCompare(b.createdAt));
    if (entries.length < 2) { return null; }
    let sum = 0;
    return HomeComponent.spark(entries.map((e) => (sum += e.points)));
  }

  /** Nombre de cours terminés, cumulé semaine par semaine sur les 8 dernières semaines. */
  get completionSpark(): string | null {
    const dates = this.progress.filter((p) => p.completed && p.completedAt).map((p) => new Date(p.completedAt as string).getTime());
    if (!dates.length) { return null; }
    const now = Date.now();
    const weeks = Array.from({ length: 8 }, (_, k) => now - (7 - k) * 7 * 86400000);
    return HomeComponent.spark(weeks.map((end) => dates.filter((d) => d <= end).length));
  }

  get totalTimeLabel(): string {
    return this.timeSpent(this.progress.reduce((s, p) => s + (p.timeSpentSeconds || 0), 0));
  }

  /** Temps passé sur les 7 cours les plus suivis (barres relatives). */
  get timeBars(): { h: number; title: string; label: string }[] {
    const top = [...this.progress].filter((p) => p.timeSpentSeconds > 0)
      .sort((a, b) => b.timeSpentSeconds - a.timeSpentSeconds).slice(0, 7);
    const max = top[0]?.timeSpentSeconds || 1;
    return top.map((p) => ({ h: Math.max(12, Math.round(p.timeSpentSeconds / max * 100)), title: p.courseTitle, label: this.timeSpent(p.timeSpentSeconds) }));
  }

  /** Points d'une courbe dans un repère 100 × 32. */
  private static spark(values: number[]): string {
    const max = Math.max(...values), min = Math.min(...values);
    const span = max - min || 1;
    return values.map((v, i) => `${(i * 100 / (values.length - 1)).toFixed(1)},${(30 - (v - min) / span * 26).toFixed(1)}`).join(' ');
  }

  // ── Étagère « Ma bibliothèque » ──

  /** Cours publiés rangés : en cours, obligatoires à commencer, autres, puis terminés. */
  private buildShelf(): void {
    const byId = new Map(this.progress.map((p) => [p.courseId, p]));
    const rank = (c: PublishedCourseLite): number => {
      const p = byId.get(c.id);
      if (p && !p.completed) { return 0; }
      if (!p && c.mandatory) { return 1; }
      if (!p) { return 2; }
      return 3;
    };
    const recent = (c: PublishedCourseLite): number => {
      const i = this.progress.findIndex((p) => p.courseId === c.id);
      return i < 0 ? 999 : i;
    };
    this.shelf = [...this.published]
      .sort((a, b) => rank(a) - rank(b) || recent(a) - recent(b))
      .slice(0, 14)
      .map((c) => {
        const p = byId.get(c.id);
        return {
          id: c.id, title: c.title, category: this.categoryLabel(c.category), mandatory: !!c.mandatory,
          video: c.contentType === 'VIDEO', deadline: c.deadline || null,
          progress: p ? (p.completed ? 100 : p.progress) : null, completed: !!p?.completed,
          height: 196 + ((c.id * 37) % 46), width: 40 + ((c.id * 13) % 12)
        };
      });
    this.orbitNodes = this.buildOrbit();
    if (!this.selectedBook || !this.shelf.some((b) => b.id === this.selectedBook!.id)) {
      this.selectedBook = this.shelf[0] || null;
    }
  }

  selectBook(book: ShelfBook): void {
    this.selectedBook = book;
  }

  bookStatus(b: ShelfBook): string {
    if (b.completed) { return 'Terminé'; }
    if (b.progress !== null) { return 'En cours'; }
    return 'À commencer';
  }

  bookAction(b: ShelfBook): string {
    if (b.completed) { return 'Revoir le cours'; }
    if (b.progress !== null) { return 'Reprendre'; }
    return b.video ? 'Regarder la vidéo' : 'Commencer le cours';
  }

  get mandatoryOnShelf(): number {
    return this.shelf.filter((b) => b.mandatory).length;
  }

  deadlineLabel(iso: string | null): string {
    if (!iso) { return '—'; }
    const [y, m, d] = iso.slice(0, 10).split('-').map(Number);
    return new Date(y, (m || 1) - 1, d || 1).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' });
  }

  // ── Dernière vidéo ──

  /** Dernier cours vidéo ouvert (le plus récent d'abord dans la progression). */
  get lastVideo(): CourseProgress | null {
    return this.progress.find((p) => this.isVideo(p.courseId)) || null;
  }

  timeSpent(seconds: number): string {
    const minutes = Math.round((seconds || 0) / 60);
    if (minutes < 60) { return `${minutes} min`; }
    return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, '0')}`;
  }

  // ── Défi du jour ──

  answerChallenge(index: number): void {
    if (this.challengePick === null) {
      this.challengePick = index;
    }
  }

  // ── À la une ──

  get featuredNews(): NewsItem | null {
    return this.highlights?.news?.[0] || null;
  }

  get otherNews(): NewsItem[] {
    return (this.highlights?.news || []).slice(1);
  }

  relativeDate(value: string): string {
    const date = new Date(value);
    const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const days = Math.round((startOfDay(new Date()) - startOfDay(date)) / 86400000);
    if (days <= 0) { return "aujourd'hui"; }
    if (days === 1) { return 'hier'; }
    return `il y a ${days} j`;
  }

  newsDay(value?: string | null): string {
    return value ? String(new Date(value).getDate()).padStart(2, '0') : '';
  }

  newsMonth(value?: string | null): string {
    return value ? new Date(value).toLocaleDateString('fr-FR', { month: 'short' }).replace('.', '') : '';
  }

  // ── Les mieux notés ──

  /** Couverture photo d'un cours (vidéo de la dernière session). */
  coverImage(category: string | null | undefined, index: number, image?: string | null): string {
    const photo = coursePhoto(category, index, image);
    return `linear-gradient(180deg, rgba(15, 28, 63, 0.15) 20%, rgba(15, 28, 63, 0.7) 100%), url('${photo}')`;
  }

  topTone(index: number): string {
    return ['n', 'c', 'g'][index % 3];
  }

  trackTop(_: number, c: HighlightCourse): number {
    return c.id;
  }

  // ── Outils ──

  categoryLabel(category?: string | null): string {
    if (!category) { return 'Cours'; }
    return CATEGORY_LABELS[category.toUpperCase()] || category;
  }

  categoryIcon(category?: string | null, video = false): string {
    if (video) { return 'fa-circle-play'; }
    const c = (category || '').toLowerCase();
    if (/(compliance|conform|aml|kyc|blanchiment)/.test(c)) { return 'fa-shield-halved'; }
    if (/(risk|risque|credit|crédit)/.test(c)) { return 'fa-chart-line'; }
    if (/(security|sécurit|securit|cyber|digital)/.test(c)) { return 'fa-lock'; }
    if (/(customer|client|relation|management)/.test(c)) { return 'fa-user-group'; }
    if (/(finance|islam)/.test(c)) { return 'fa-layer-group'; }
    return 'fa-book';
  }

  private isVideo(courseId: number): boolean {
    return this.published.some((c) => c.id === courseId && c.contentType === 'VIDEO');
  }

  private isMandatory(courseId: number): boolean {
    return this.published.some((c) => c.id === courseId && !!c.mandatory);
  }
}
