import { Component, OnInit } from '@angular/core';

import { AuthService } from '../../services/auth.service';
import {
  CalendarEvent, DayValue, PUBLICATION_LABELS, StatisticsService, StatsCourseRow, StatsOverview, StatsUserRow,
  formatDuration, relativeDate
} from '../../services/statistics.service';

type SeriesKey = 'logins' | 'activeLearners' | 'enrollments' | 'completions' | 'points';
type UserSort = 'time' | 'logins' | 'recent' | 'completed' | 'points';

interface ChartPoint { x: number; y: number; value: number; date: string; }
interface DonutSlice { status: string; label: string; count: number; percent: number; color: string; dash: string; offset: number; }
interface KpiCard { label: string; value: string; sub: string; icon: string; tone: string; bars: number[]; }
interface Goal { label: string; percent: number; value: string; detail: string; tone: string; }
interface CalendarDay {
  date: Date; key: string; day: number; inMonth: boolean; isToday: boolean; isFuture: boolean;
  logins: number; level: number; events: CalendarEvent[]; dots: string[];
}
interface Reminder { icon: string; title: string; detail: string; link?: string; tone: string; }
interface UserBar { id: number; name: string; fullName: string; enrollments: number; sessions: number; enrollPct: number; sessionPct: number; }
interface ProgressSlice { key: string; label: string; value: number; percent: number; color: string; dash: string; offset: number; }

/** Couleur et icône de chaque type d'événement du calendrier. */
export const EVENT_STYLES: { [type: string]: { color: string; icon: string; label: string } } = {
  // Couleurs de la charte Wifak Bank (bleu, bleu nuit, rouge, gris).
  USER_CREATED: { color: '#5f86bd', icon: 'ni-single-02', label: 'Nouveau compte' },
  COURSE_CREATED: { color: '#697071', icon: 'ni-books', label: 'Cours créé' },
  COURSE_SUBMITTED: { color: '#e06a7a', icon: 'ni-send', label: 'Soumis pour validation' },
  COURSE_PUBLISHED: { color: '#1c4e8b', icon: 'ni-check-bold', label: 'Cours publié' },
  COURSE_COMPLETED: { color: '#1f436a', icon: 'ni-trophy', label: 'Cours terminé' },
  REVIEW: { color: '#cf293e', icon: 'ni-favourite-28', label: 'Avis' }
};

const MONTHS = ['Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin', 'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre'];
const CHART_W = 600;
const CHART_H = 200;

/**
 * Page « Tableau de bord » : courbe d'activité, statut des
 * cours, indicateurs, objectifs de formation, activités récentes, tableaux
 * des utilisateurs et des cours, et un panneau latéral avec un calendrier
 * (connexions et événements de chaque jour) et des rappels.
 */
@Component({
  selector: 'app-tables',
  templateUrl: './tables.component.html',
  styleUrls: ['./tables-mosaic.component.scss']
})
export class TablesComponent implements OnInit {
  stats: StatsOverview | null = null;
  loading = false;
  error = '';

  series: SeriesKey = 'logins';
  readonly seriesTabs: { key: SeriesKey; label: string; unit: string }[] = [
    { key: 'logins', label: 'Connexions', unit: 'connexions' },
    { key: 'activeLearners', label: 'Apprenants actifs', unit: 'apprenants' },
    { key: 'enrollments', label: 'Cours commencés', unit: 'cours commencés' },
    { key: 'completions', label: 'Cours terminés', unit: 'cours terminés' },
    { key: 'points', label: 'Points', unit: 'points' }
  ];

  userSearch = '';
  userSort: UserSort = 'time';
  courseSearch = '';
  /** Pages des tableaux paginés (utilisateurs, cours). */
  userPage = 1;
  coursePage = 1;

  readonly publicationLabels = PUBLICATION_LABELS;
  readonly publicationOrder = ['PUBLISHED', 'PENDING_REVIEW', 'CHANGES_REQUESTED', 'DRAFT', 'REJECTED'];
  readonly publicationColors: { [status: string]: string } = {
    PUBLISHED: '#1c4e8b', PENDING_REVIEW: '#98abc7', CHANGES_REQUESTED: '#e06a7a', DRAFT: '#c4cacb', REJECTED: '#9f2834'
  };
  readonly eventStyles = EVENT_STYLES;
  readonly weekDays = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
  readonly duration = formatDuration;
  readonly relative = relativeDate;

  // ── Courbe d'activité ──
  chartPoints: ChartPoint[] = [];
  linePath = '';
  areaPath = '';
  chartMax = 0;
  chartTotal = 0;
  gridValues: number[] = [];
  xLabels: { left: number; label: string }[] = [];
  hoverIndex: number | null = null;

  // ── Blocs calculés ──
  donut: DonutSlice[] = [];
  userBars: UserBar[] = [];
  userBarsSort: 'enrollments' | 'sessions' = 'enrollments';
  progressSlices: ProgressSlice[] = [];
  progressTotal = 0;
  kpiCards: KpiCard[] = [];
  goals: Goal[] = [];
  recentEvents: CalendarEvent[] = [];
  reminders: Reminder[] = [];

  // ── Calendrier ──
  viewYear = new Date().getFullYear();
  viewMonth = new Date().getMonth();
  calendarWeeks: CalendarDay[][] = [];
  selectedKey = this.dayKey(new Date());
  private eventsByDay: { [day: string]: CalendarEvent[] } = {};
  private loginsByDay: { [day: string]: number } = {};
  private loginLevels: number[] = [];

  // ── Mosaïque géante ──
  /** Tâches cochées dans le bloc-notes « À faire » (simple aide-mémoire visuel). */
  todoDone: { [key: string]: boolean } = {};
  readonly flowOrder = ['DRAFT', 'PENDING_REVIEW', 'CHANGES_REQUESTED', 'PUBLISHED'];
  private readonly flowInfo: { [status: string]: { icon: string; hint: string; action: string; link: string } } = {
    DRAFT: { icon: 'fa-pen', hint: 'En rédaction par les formateurs', action: 'Voir les brouillons', link: '/admin/courses' },
    PENDING_REVIEW: { icon: 'fa-hourglass-half', hint: 'Attendent votre décision', action: 'Valider maintenant', link: '/admin/publications' },
    CHANGES_REQUESTED: { icon: 'fa-undo', hint: 'Renvoyés aux formateurs', action: 'Relancer', link: '/admin/publications' },
    PUBLISHED: { icon: 'fa-check', hint: 'Visibles par les apprenants', action: 'Voir les cours', link: '/admin/courses' }
  };

  constructor(private statisticsService: StatisticsService, private authService: AuthService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.statisticsService.getOverview().subscribe({
      next: (stats) => {
        this.stats = stats;
        this.loading = false;
        this.prepare();
      },
      error: (err) => {
        this.error = err?.status === 403
          ? 'Vous n\'avez pas la permission de consulter les statistiques.'
          : (err?.error?.message || 'Impossible de charger les statistiques.');
        this.loading = false;
      }
    });
  }

  private prepare(): void {
    if (!this.stats) {
      return;
    }
    this.buildChart();
    this.buildDonut();
    this.buildUserBars();
    this.buildProgressDonut();
    this.buildKpis();
    this.buildGoals();
    this.indexCalendar();
    this.recentEvents = (this.stats.events || []).slice(0, 7);
    this.buildReminders();
    this.buildCalendar();
  }

  // ═════════════════════ Utilisateur connecté ═════════════════════
  get me() {
    return this.authService.getCurrentUser();
  }

  get greeting(): string {
    const first = (this.me?.fullName || '').trim().split(/\s+/)[0];
    const hour = new Date().getHours();
    const hello = hour < 18 ? 'Bonjour' : 'Bonsoir';
    return first ? `${hello} ${first}` : hello;
  }

  get todayLabel(): string {
    const d = new Date();
    return `${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
  }

  // ═════════════════════ Courbe d'activité ═════════════════════
  selectSeries(key: SeriesKey): void {
    this.series = key;
    this.hoverIndex = null;
    this.buildChart();
  }

  get currentSeries(): DayValue[] {
    return this.stats?.daily?.[this.series] || [];
  }

  get currentUnit(): string {
    return this.seriesTabs.find((t) => t.key === this.series)?.unit || '';
  }

  get hoverPoint(): ChartPoint | null {
    return this.hoverIndex === null ? null : this.chartPoints[this.hoverIndex] || null;
  }

  private buildChart(): void {
    const data = this.currentSeries;
    const values = data.map((d) => d.value || 0);
    this.chartTotal = values.reduce((a, b) => a + b, 0);
    this.chartMax = this.niceMax(Math.max(0, ...values));
    const n = Math.max(1, data.length - 1);
    this.chartPoints = data.map((d, i) => ({
      x: (i / n) * CHART_W,
      y: CHART_H - ((d.value || 0) / this.chartMax) * (CHART_H - 12),
      value: d.value || 0,
      date: d.date
    }));
    this.linePath = this.smoothPath(this.chartPoints);
    this.areaPath = this.chartPoints.length
      ? `${this.linePath} L ${CHART_W} ${CHART_H} L 0 ${CHART_H} Z`
      : '';
    this.gridValues = [this.chartMax, Math.round(this.chartMax * 2 / 3), Math.round(this.chartMax / 3), 0];
    this.xLabels = data
      .map((d, i) => ({ i, d }))
      .filter(({ i }) => i % 6 === 0 || i === data.length - 1)
      .map(({ i, d }) => ({ left: (i / n) * 100, label: this.shortDate(d.date) }));
  }

  /** Courbe lissée (spline) qui ne dépasse jamais le haut ni le bas du graphique. */
  private smoothPath(points: ChartPoint[]): string {
    if (!points.length) {
      return '';
    }
    const clamp = (y: number) => Math.max(0, Math.min(CHART_H, y));
    let d = `M ${points[0].x} ${points[0].y}`;
    for (let i = 0; i < points.length - 1; i++) {
      const p0 = points[i - 1] || points[i];
      const p1 = points[i];
      const p2 = points[i + 1];
      const p3 = points[i + 2] || p2;
      const c1x = p1.x + (p2.x - p0.x) / 6;
      const c1y = clamp(p1.y + (p2.y - p0.y) / 6);
      const c2x = p2.x - (p3.x - p1.x) / 6;
      const c2y = clamp(p2.y - (p3.y - p1.y) / 6);
      d += ` C ${c1x.toFixed(1)} ${c1y.toFixed(1)} ${c2x.toFixed(1)} ${c2y.toFixed(1)} ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
    }
    return d;
  }

  private niceMax(value: number): number {
    if (value <= 3) {
      return 3;
    }
    const steps = [1, 2, 2.5, 3, 5, 10];
    const magnitude = Math.pow(10, Math.floor(Math.log10(value)));
    for (const s of steps) {
      if (s * magnitude >= value) {
        const max = s * magnitude;
        return max % 3 === 0 ? max : Math.ceil(max / 3) * 3;
      }
    }
    return Math.ceil(value / 3) * 3;
  }

  pointLeft(point: ChartPoint): number {
    return (point.x / CHART_W) * 100;
  }

  pointTop(point: ChartPoint): number {
    return (point.y / CHART_H) * 100;
  }

  // ═════════════════════ Statut des cours (anneau) ═════════════════════
  private buildDonut(): void {
    const total = this.publicationOrder.reduce((sum, s) => sum + this.publicationCount(s), 0);
    const circumference = 2 * Math.PI * 52;
    let offset = 0;
    this.donut = this.publicationOrder
      .map((status) => ({ status, count: this.publicationCount(status) }))
      .filter((s) => s.count > 0)
      .map((s) => {
        const fraction = total ? s.count / total : 0;
        const length = Math.max(0, fraction * circumference - (fraction < 1 ? 3 : 0));
        const slice: DonutSlice = {
          status: s.status,
          label: PUBLICATION_LABELS[s.status] || s.status,
          count: s.count,
          percent: Math.round(fraction * 100),
          color: this.publicationColors[s.status],
          dash: `${length.toFixed(2)} ${circumference.toFixed(2)}`,
          offset: -offset
        };
        offset += fraction * circumference;
        return slice;
      });
  }

  // ═════════════════════ Inscriptions / sessions par utilisateur ═════════════════════
  buildUserBars(): void {
    const users = (this.stats?.users || []).filter((u) => u.coursesStarted > 0 || u.loginCount > 0);
    const key = this.userBarsSort;
    const top = [...users]
      .sort((a, b) => key === 'enrollments'
        ? (b.coursesStarted - a.coursesStarted) || (b.loginCount - a.loginCount)
        : (b.loginCount - a.loginCount) || (b.coursesStarted - a.coursesStarted))
      .slice(0, 8);
    const maxEnroll = Math.max(1, ...top.map((u) => u.coursesStarted));
    const maxSessions = Math.max(1, ...top.map((u) => u.loginCount));
    this.userBars = top.map((u) => ({
      id: u.id,
      fullName: u.fullName,
      name: this.shortName(u.fullName),
      enrollments: u.coursesStarted,
      sessions: u.loginCount,
      enrollPct: (u.coursesStarted / maxEnroll) * 100,
      sessionPct: (u.loginCount / maxSessions) * 100
    }));
  }

  sortUserBars(key: 'enrollments' | 'sessions'): void {
    this.userBarsSort = key;
    this.buildUserBars();
  }

  private shortName(fullName: string): string {
    const parts = (fullName || '').trim().split(/\s+/);
    return parts.length > 1 ? `${parts[0]} ${parts[parts.length - 1].charAt(0)}.` : parts[0] || '—';
  }

  // ═════════════════════ Avancement : pas commencé / en cours / terminé ═════════════════════
  private buildProgressDonut(): void {
    const p = this.stats?.courseProgress;
    const values = [
      { key: 'completed', label: 'Terminés', value: p?.completed || 0, color: '#1f436a' },
      { key: 'inProgress', label: 'En cours', value: p?.inProgress || 0, color: '#5f86bd' },
      { key: 'notStarted', label: 'Pas commencés', value: p?.notStarted || 0, color: '#c4cacb' }
    ];
    this.progressTotal = values.reduce((sum, v) => sum + v.value, 0);
    const circumference = 2 * Math.PI * 52;
    let offset = 0;
    this.progressSlices = values.map((v) => {
      const fraction = this.progressTotal ? v.value / this.progressTotal : 0;
      const length = Math.max(0, fraction * circumference - (fraction > 0 && fraction < 1 ? 3 : 0));
      const slice: ProgressSlice = {
        ...v, percent: Math.round(fraction * 100),
        dash: `${length.toFixed(2)} ${circumference.toFixed(2)}`, offset: -offset
      };
      offset += fraction * circumference;
      return slice;
    });
  }

  // ═════════════════════ Cartes d'indicateurs ═════════════════════
  private buildKpis(): void {
    const k = this.stats!.kpis;
    const last = (key: string) => (this.stats!.daily?.[key] || []).slice(-14).map((d) => d.value || 0);
    const norm = (values: number[]) => {
      const max = Math.max(1, ...values);
      return values.map((v) => Math.max(6, Math.round((v / max) * 100)));
    };
    this.kpiCards = [
      { label: 'Utilisateurs', value: this.formatNumber(k.totalUsers), sub: `${k.activeUsers7d} actifs cette semaine`,
        icon: 'ni-single-02', tone: 'navy', bars: norm(last('activeLearners')) },
      { label: 'Connexions (30 j)', value: this.formatNumber(k.logins30d), sub: `${k.loginsToday} aujourd'hui`,
        icon: 'ni-key-25', tone: 'red', bars: norm(last('logins')) },
      { label: 'Temps de formation', value: formatDuration(k.learningSeconds),
        sub: `${formatDuration(k.avgLearningSecondsPerLearner)} par apprenant`,
        icon: 'ni-time-alarm', tone: 'blue', bars: norm(last('enrollments')) },
      { label: 'Cours terminés', value: this.formatNumber(k.completions), sub: `taux de réussite : ${k.completionRate} %`,
        icon: 'ni-trophy', tone: 'grey', bars: norm(last('completions')) }
    ];
  }

  // ═════════════════════ Objectifs (barres de progression) ═════════════════════
  private buildGoals(): void {
    const k = this.stats!.kpis;
    const pct = (a: number, b: number) => (b ? Math.round((100 * a) / b) : 0);
    this.goals = [
      { label: 'Cours terminés', percent: k.completionRate, value: `${k.completionRate} %`,
        detail: `${k.completions} / ${k.enrollments} cours commencés`, tone: 'navy' },
      { label: 'Réussite aux quiz', percent: k.quizSuccessRate || 0,
        value: k.quizSuccessRate !== null ? `${k.quizSuccessRate} %` : '—',
        detail: `${k.quizCorrect} / ${k.quizAnswered} bonnes réponses`, tone: 'blue' },
      { label: 'Satisfaction des apprenants', percent: k.averageRating ? Math.round((k.averageRating / 5) * 100) : 0,
        value: k.averageRating !== null ? `${k.averageRating.toLocaleString('fr-FR')} / 5` : '—',
        detail: `${k.reviews} avis publiés`, tone: 'red' },
      { label: 'Comptes actifs (30 j)', percent: pct(k.activeUsers30d, k.totalUsers),
        value: `${pct(k.activeUsers30d, k.totalUsers)} %`, detail: `${k.activeUsers30d} / ${k.totalUsers} utilisateurs`, tone: 'grey' }
    ];
  }

  // ═════════════════════ Calendrier ═════════════════════
  private indexCalendar(): void {
    this.eventsByDay = {};
    for (const event of this.stats?.events || []) {
      const key = this.dayKey(new Date(event.date));
      (this.eventsByDay[key] = this.eventsByDay[key] || []).push(event);
    }
    this.loginsByDay = { ...(this.stats?.loginsByDay || {}) };
    // Seuils d'intensité (quartiles des jours avec connexions).
    const counts = Object.values(this.loginsByDay).filter((v) => v > 0).sort((a, b) => a - b);
    const q = (p: number) => counts.length ? counts[Math.min(counts.length - 1, Math.floor(p * counts.length))] : 0;
    this.loginLevels = [q(0.25), q(0.5), q(0.75)];
  }

  buildCalendar(): void {
    const first = new Date(this.viewYear, this.viewMonth, 1);
    const start = new Date(first);
    start.setDate(1 - ((first.getDay() + 6) % 7)); // lundi de la première semaine
    const todayKey = this.dayKey(new Date());
    const now = new Date();
    const weeks: CalendarDay[][] = [];
    const cursor = new Date(start);
    for (let w = 0; w < 6; w++) {
      const week: CalendarDay[] = [];
      for (let d = 0; d < 7; d++) {
        const key = this.dayKey(cursor);
        const logins = this.loginsByDay[key] || 0;
        const events = this.eventsByDay[key] || [];
        const dots = Array.from(new Set(events.map((e) => EVENT_STYLES[e.type]?.color || '#808b8c'))).slice(0, 3);
        week.push({
          date: new Date(cursor), key, day: cursor.getDate(), inMonth: cursor.getMonth() === this.viewMonth,
          isToday: key === todayKey, isFuture: cursor.getTime() > now.getTime(),
          logins, level: this.levelOf(logins), events, dots
        });
        cursor.setDate(cursor.getDate() + 1);
      }
      weeks.push(week);
      if (cursor.getMonth() !== this.viewMonth && w >= 4) {
        break;
      }
    }
    this.calendarWeeks = weeks;
  }

  private levelOf(logins: number): number {
    if (!logins) {
      return 0;
    }
    const [q1, q2, q3] = this.loginLevels;
    return logins <= q1 ? 1 : logins <= q2 ? 2 : logins <= q3 ? 3 : 4;
  }

  get monthLabel(): string {
    return `${MONTHS[this.viewMonth]} ${this.viewYear}`;
  }

  /** On peut remonter 12 mois en arrière (période couverte par les données). */
  get canGoBack(): boolean {
    const limit = new Date();
    limit.setMonth(limit.getMonth() - 11);
    return this.viewYear > limit.getFullYear() || (this.viewYear === limit.getFullYear() && this.viewMonth > limit.getMonth());
  }

  get canGoForward(): boolean {
    const now = new Date();
    return this.viewYear < now.getFullYear() || (this.viewYear === now.getFullYear() && this.viewMonth < now.getMonth());
  }

  changeMonth(delta: number): void {
    const d = new Date(this.viewYear, this.viewMonth + delta, 1);
    this.viewYear = d.getFullYear();
    this.viewMonth = d.getMonth();
    this.buildCalendar();
  }

  goToday(): void {
    const now = new Date();
    this.viewYear = now.getFullYear();
    this.viewMonth = now.getMonth();
    this.selectedKey = this.dayKey(now);
    this.buildCalendar();
  }

  selectDay(day: CalendarDay): void {
    if (day.isFuture) {
      return;
    }
    this.selectedKey = day.key;
    if (!day.inMonth) {
      this.viewYear = day.date.getFullYear();
      this.viewMonth = day.date.getMonth();
      this.buildCalendar();
    }
  }

  get selectedEvents(): CalendarEvent[] {
    return this.eventsByDay[this.selectedKey] || [];
  }

  get selectedLogins(): number {
    return this.loginsByDay[this.selectedKey] || 0;
  }

  get selectedLabel(): string {
    const [y, m, d] = this.selectedKey.split('-').map(Number);
    const date = new Date(y, m - 1, d);
    const label = date.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
    return label.charAt(0).toUpperCase() + label.slice(1);
  }

  dayTitle(day: CalendarDay): string {
    const parts = [`${day.logins} connexion${day.logins > 1 ? 's' : ''}`];
    if (day.events.length) {
      parts.push(`${day.events.length} événement${day.events.length > 1 ? 's' : ''}`);
    }
    return parts.join(' · ');
  }

  // ═════════════════════ Mosaïque géante ═════════════════════
  get firstName(): string {
    return (this.me?.fullName || '').trim().split(/\s+/)[0] || '';
  }

  get todayLong(): string {
    const label = new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
    return label.charAt(0).toUpperCase() + label.slice(1);
  }

  /** Les n dernières valeurs d'une série journalière. */
  lastValues(key: string, n: number): number[] {
    return (this.stats?.daily?.[key] || []).slice(-n).map((d) => d.value || 0);
  }

  /** Total des 7 derniers jours d'une série. */
  weekSum(key: string): number {
    return this.lastValues(key, 7).reduce((a, b) => a + b, 0);
  }

  /** Hauteurs (en %) de mini-barres pour les n derniers jours. */
  miniBars(key: string, n: number): number[] {
    const values = this.lastValues(key, n);
    const max = Math.max(1, ...values);
    return values.map((v) => Math.max(10, Math.round((v / max) * 100)));
  }

  readonly weekRows: { key: string; label: string }[] = [
    { key: 'logins', label: 'Connexions' },
    { key: 'activeLearners', label: 'Apprenants actifs' },
    { key: 'enrollments', label: 'Cours commencés' },
    { key: 'completions', label: 'Cours terminés' },
    { key: 'points', label: 'Points gagnés' }
  ];

  /** Courbe lissée (aire + ligne) d'une série, dans une boîte w × h. */
  sparkPath(key: string, n: number, w: number, h: number): { line: string; area: string; endX: number; endY: number } {
    const values = this.lastValues(key, n);
    if (values.length < 2) {
      return { line: '', area: '', endX: 0, endY: h };
    }
    const max = Math.max(1, ...values) * 1.12;
    const pts = values.map((v, i) => ({ x: (i / (values.length - 1)) * w, y: h - (v / max) * (h - 4), value: v, date: '' }));
    const line = this.smoothPathIn(pts, h);
    const last = pts[pts.length - 1];
    return { line, area: `${line} L ${w} ${h} L 0 ${h} Z`, endX: (last.x / w) * 100, endY: (last.y / h) * 100 };
  }

  private smoothPathIn(points: ChartPoint[], h: number): string {
    const clamp = (y: number) => Math.max(0, Math.min(h, y));
    let d = `M ${points[0].x} ${points[0].y}`;
    for (let i = 0; i < points.length - 1; i++) {
      const p0 = points[i - 1] || points[i];
      const p1 = points[i];
      const p2 = points[i + 1];
      const p3 = points[i + 2] || p2;
      d += ` C ${(p1.x + (p2.x - p0.x) / 6).toFixed(1)} ${clamp(p1.y + (p2.y - p0.y) / 6).toFixed(1)}`
        + ` ${(p2.x - (p3.x - p1.x) / 6).toFixed(1)} ${clamp(p2.y - (p3.y - p1.y) / 6).toFixed(1)}`
        + ` ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
    }
    return d;
  }

  /** Apprenants récemment actifs (pour les pastilles de la tuile Utilisateurs). */
  get recentUsers(): StatsUserRow[] {
    const t = (v?: string | null) => (v ? new Date(v).getTime() : 0);
    return [...(this.stats?.users || [])]
      .filter((u) => u.lastActivityAt || u.lastLoginAt)
      .sort((a, b) => Math.max(t(b.lastActivityAt), t(b.lastLoginAt)) - Math.max(t(a.lastActivityAt), t(a.lastLoginAt)))
      .slice(0, 5);
  }

  get inactiveLearners(): number {
    const limit = Date.now() - 14 * 86400000;
    return (this.stats?.users || []).filter((u) => u.coursesStarted > u.coursesCompleted
      && (!u.lastActivityAt || new Date(u.lastActivityAt).getTime() < limit)).length;
  }

  get neverConnected(): number {
    return (this.stats?.users || []).filter((u) => u.active && !u.lastLoginAt && !u.loginCount).length;
  }

  /** Liste « À faire » du bloc-notes. */
  get todoItems(): { key: string; label: string; count: number; hot: boolean; link: string }[] {
    return [
      { key: 'pending', label: 'Cours à valider', count: this.publicationCount('PENDING_REVIEW'), hot: true, link: '/admin/publications' },
      { key: 'changes', label: 'Modifications demandées', count: this.publicationCount('CHANGES_REQUESTED'), hot: false, link: '/admin/publications' },
      { key: 'drafts', label: 'Brouillons', count: this.publicationCount('DRAFT'), hot: false, link: '/admin/courses' },
      { key: 'inactive', label: 'Apprenants à relancer', count: this.inactiveLearners, hot: false, link: '/admin/users' },
      { key: 'never', label: 'Comptes jamais connectés', count: this.neverConnected, hot: false, link: '/admin/users' }
    ];
  }

  toggleTodo(key: string): void {
    this.todoDone[key] = !this.todoDone[key];
  }

  get todoDoneCount(): number {
    return this.todoItems.filter((t) => this.todoDone[t.key]).length;
  }

  /** Étapes du cycle de vie des cours, avec les premiers titres concernés. */
  get flowStages(): { status: string; label: string; count: number; percent: number; color: string; icon: string;
                      hint: string; action: string; link: string; titles: string[]; more: number }[] {
    const total = Math.max(1, this.stats?.kpis.totalCourses || 0);
    return this.flowOrder.map((status) => {
      const courses = (this.stats?.courses || []).filter((c) => c.status === status);
      const count = this.publicationCount(status);
      const info = this.flowInfo[status];
      return {
        status, label: PUBLICATION_LABELS[status] || status, count, percent: Math.round((count / total) * 100),
        color: this.publicationColors[status], icon: info.icon, hint: info.hint, action: info.action, link: info.link,
        titles: courses.slice(0, 2).map((c) => c.title), more: Math.max(0, count - 2)
      };
    });
  }

  /** Segments de la barre de statut (tuile « Cours publiés »). */
  get publicationSegments(): { label: string; count: number; color: string }[] {
    return this.publicationOrder
      .map((status) => ({ label: PUBLICATION_LABELS[status] || status, count: this.publicationCount(status), color: this.publicationColors[status] }))
      .filter((s) => s.count > 0);
  }

  /** Jauges demi-cercle des objectifs (pathLength = 100). */
  gaugeDash(percent: number): string {
    const p = Math.max(0, Math.min(100, percent || 0));
    return `${p} 100`;
  }

  goalColor(tone: string): string {
    return ({ navy: '#1C4E8B', blue: '#3B7AC4', red: '#CE2A3D', grey: '#808C8C' } as { [t: string]: string })[tone] || '#1C4E8B';
  }

  /** Anneau du taux de réussite (degrés). */
  get completionDeg(): number {
    return Math.round((this.stats?.kpis.completionRate || 0) * 3.6);
  }

  // ═════════════════════ Rappels ═════════════════════
  private buildReminders(): void {
    const s = this.stats!;
    const reminders: Reminder[] = [];
    const pending = s.courses.filter((c) => c.status === 'PENDING_REVIEW');
    const submitted = (s.events || []).filter((e) => e.type === 'COURSE_SUBMITTED');
    pending.slice(0, 3).forEach((c) => {
      const event = submitted.find((e) => e.courseId === c.id);
      reminders.push({
        icon: 'ni-bell-55', tone: 'red', link: '/admin/publications',
        title: `Valider « ${c.title} »`,
        detail: event ? `Soumis ${relativeDate(event.date)}${c.creatorFullName ? ' par ' + c.creatorFullName : ''}` : 'En attente de validation'
      });
    });
    if (pending.length > 3) {
      reminders.push({ icon: 'ni-bell-55', tone: 'red', link: '/admin/publications',
        title: `${pending.length - 3} autre(s) cours à valider`, detail: 'Page Validations' });
    }
    const limit = Date.now() - 14 * 86400000;
    const inactive = s.users.filter((u) => u.coursesStarted > u.coursesCompleted
      && (!u.lastActivityAt || new Date(u.lastActivityAt).getTime() < limit));
    if (inactive.length) {
      reminders.push({ icon: 'ni-user-run', tone: 'grey',
        title: `Relancer ${inactive.length} apprenant${inactive.length > 1 ? 's' : ''} inactif${inactive.length > 1 ? 's' : ''}`,
        detail: `Cours non terminés, aucune activité depuis 14 jours : ${inactive.slice(0, 2).map((u) => u.fullName).join(', ')}${inactive.length > 2 ? '…' : ''}` });
    }
    const never = s.users.filter((u) => u.active && !u.lastLoginAt && !u.loginCount);
    if (never.length) {
      reminders.push({ icon: 'ni-email-83', tone: 'navy', link: '/admin/users',
        title: `${never.length} compte${never.length > 1 ? 's' : ''} jamais connecté${never.length > 1 ? 's' : ''}`,
        detail: 'Vérifier que les accès ont bien été transmis' });
    }
    const empty = s.courses.filter((c) => c.status === 'PUBLISHED' && c.learners === 0);
    if (empty.length) {
      reminders.push({ icon: 'ni-books', tone: 'blue', link: '/admin/courses',
        title: `${empty.length} cours publié${empty.length > 1 ? 's' : ''} sans apprenant`,
        detail: 'À promouvoir auprès des équipes' });
    }
    this.reminders = reminders;
  }

  // ═════════════════════ Utilisateurs ═════════════════════
  get filteredUsers(): StatsUserRow[] {
    const q = this.userSearch.trim().toLowerCase();
    const rows = (this.stats?.users || []).filter((u) =>
      !q || `${u.fullName} ${u.email} ${u.profils}`.toLowerCase().includes(q));
    const time = (v?: string | null) => (v ? new Date(v).getTime() : 0);
    const sorters: { [k in UserSort]: (a: StatsUserRow, b: StatsUserRow) => number } = {
      time: (a, b) => b.timeSpentSeconds - a.timeSpentSeconds,
      logins: (a, b) => b.loginCount - a.loginCount,
      recent: (a, b) => time(b.lastLoginAt) - time(a.lastLoginAt),
      completed: (a, b) => b.coursesCompleted - a.coursesCompleted,
      points: (a, b) => b.points - a.points
    };
    return [...rows].sort(sorters[this.userSort]);
  }

  get maxUserTime(): number {
    return Math.max(1, ...(this.stats?.users || []).map((u) => u.timeSpentSeconds));
  }

  initials(name: string): string {
    return (name || '?').split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]).join('').toUpperCase();
  }

  // ═════════════════════ Cours ═════════════════════
  get filteredCourses(): StatsCourseRow[] {
    const q = this.courseSearch.trim().toLowerCase();
    return (this.stats?.courses || []).filter((c) =>
      !q || `${c.title} ${c.category || ''} ${c.creatorFullName || ''}`.toLowerCase().includes(q));
  }

  get maxCategoryLearners(): number {
    return Math.max(1, ...(this.stats?.categories || []).map((c) => c.learners));
  }

  get totalCourses(): number {
    return Math.max(1, this.stats?.kpis.totalCourses || 0);
  }

  publicationCount(status: string): number {
    return this.stats?.publication?.[status] || 0;
  }

  eventColor(type: string): string {
    return EVENT_STYLES[type]?.color || '#808b8c';
  }

  eventIcon(type: string): string {
    return EVENT_STYLES[type]?.icon || 'ni-bell-55';
  }

  timeOf(value: string): string {
    return new Date(value).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  }

  formatNumber(value: number | null | undefined): string {
    return (value || 0).toLocaleString('fr-FR');
  }

  longDate(value: string): string {
    const [y, m, d] = value.split('-').map(Number);
    const label = new Date(y, m - 1, d).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
    return label.charAt(0).toUpperCase() + label.slice(1);
  }

  private shortDate(value: string): string {
    const [y, m, d] = value.split('-').map(Number);
    return new Date(y, m - 1, d).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
  }

  private dayKey(date: Date): string {
    const m = (date.getMonth() + 1).toString().padStart(2, '0');
    const d = date.getDate().toString().padStart(2, '0');
    return `${date.getFullYear()}-${m}-${d}`;
  }
}
