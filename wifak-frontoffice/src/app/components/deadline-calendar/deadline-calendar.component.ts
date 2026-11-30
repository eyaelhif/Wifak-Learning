import { Component, OnInit } from '@angular/core';
import { forkJoin, of } from 'rxjs';
import { catchError } from 'rxjs/operators';
import { CourseAiService, PublishedCourseLite } from '../../services/course-ai.service';
import { CourseProgress, LearningProgressService } from '../../services/learning-progress.service';

/** État d'une échéance pour l'apprenant connecté. */
export type DeadlineState = 'done' | 'late' | 'soon' | 'todo';

export interface DeadlineItem {
  id: number;
  title: string;
  date: string;          // AAAA-MM-JJ
  mandatory: boolean;
  video: boolean;
  progress: number | null;   // null : pas encore commencé
  state: DeadlineState;
  daysLeft: number;
}

interface CalendarDay {
  date: string;          // AAAA-MM-JJ
  day: number;
  inMonth: boolean;
  today: boolean;
  items: DeadlineItem[];
}

/**
 * Calendrier des dates limites (accueil du frontoffice) : les cours publiés qui ont une date
 * limite, avec leur état pour l'apprenant (terminé, en retard, bientôt, à faire).
 */
@Component({
  selector: 'app-deadline-calendar',
  templateUrl: './deadline-calendar.component.html',
  styleUrls: ['./deadline-calendar.component.scss']
})
export class DeadlineCalendarComponent implements OnInit {
  readonly weekDays = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
  loading = true;
  items: DeadlineItem[] = [];
  month = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
  weeks: CalendarDay[][] = [];
  // Semaine affichée dans l'éphéméride (lundi → dimanche)
  week: CalendarDay[] = [];
  weekStart = DeadlineCalendarComponent.mondayOf(new Date());
  selectedDate: string | null = null;
  private readonly todayIso = DeadlineCalendarComponent.iso(new Date());
  readonly todayIsoValue = this.todayIso;

  constructor(private courseAiService: CourseAiService, private learningProgressService: LearningProgressService) {}

  ngOnInit(): void {
    forkJoin({
      courses: this.courseAiService.getPublishedCourses().pipe(catchError(() => of([] as PublishedCourseLite[]))),
      progress: this.learningProgressService.getMyProgress().pipe(catchError(() => of([] as CourseProgress[])))
    }).subscribe(({ courses, progress }) => {
      const byId = new Map(progress.map((p) => [p.courseId, p]));
      this.items = courses
        .filter((c) => !!c.deadline)
        .map((c) => this.toItem(c, byId.get(c.id)))
        .sort((a, b) => a.date.localeCompare(b.date));
      this.loading = false;
      this.buildMonth();
      this.buildWeek();
    });
  }

  private toItem(c: PublishedCourseLite, p?: CourseProgress): DeadlineItem {
    const date = (c.deadline || '').slice(0, 10);
    const daysLeft = Math.round((DeadlineCalendarComponent.parse(date).getTime()
      - DeadlineCalendarComponent.parse(this.todayIso).getTime()) / 86400000);
    const done = !!p?.completed;
    const state: DeadlineState = done ? 'done' : daysLeft < 0 ? 'late' : daysLeft <= 7 ? 'soon' : 'todo';
    return {
      id: c.id, title: c.title, date, mandatory: !!c.mandatory, video: c.contentType === 'VIDEO',
      progress: p ? (p.completed ? 100 : p.progress) : null, state, daysLeft
    };
  }

  /** Échéances à afficher sous le calendrier : celles du jour choisi, sinon les retards et les prochaines. */
  get listed(): DeadlineItem[] {
    if (this.selectedDate) {
      return this.items.filter((i) => i.date === this.selectedDate);
    }
    const late = this.items.filter((i) => i.state === 'late');
    const next = this.items.filter((i) => i.state === 'soon' || i.state === 'todo');
    // toutes les échéances : la liste défile au-delà de 4 (deadline-calendar.component.scss)
    return [...late, ...next];
  }

  get lateCount(): number {
    return this.items.filter((i) => i.state === 'late').length;
  }

  get monthLabel(): string {
    const label = this.month.toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' });
    return label.charAt(0).toUpperCase() + label.slice(1);
  }

  changeMonth(delta: number): void {
    this.month = new Date(this.month.getFullYear(), this.month.getMonth() + delta, 1);
    this.selectedDate = null;
    this.buildMonth();
  }

  selectDay(day: CalendarDay): void {
    if (!day.items.length) { return; }
    this.selectedDate = this.selectedDate === day.date ? null : day.date;
  }

  /** Couleur du point d'un jour : le cas le plus urgent l'emporte. */
  dayState(day: CalendarDay): DeadlineState | null {
    const order: DeadlineState[] = ['late', 'soon', 'todo', 'done'];
    return order.find((s) => day.items.some((i) => i.state === s)) || null;
  }

  dueLabel(i: DeadlineItem): string {
    if (i.state === 'done') { return 'Terminé'; }
    if (i.daysLeft < 0) { return `En retard de ${-i.daysLeft} j`; }
    if (i.daysLeft === 0) { return "Aujourd'hui"; }
    if (i.daysLeft === 1) { return 'Demain'; }
    return `Dans ${i.daysLeft} jours`;
  }

  dateLabel(iso: string): string {
    return DeadlineCalendarComponent.parse(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' });
  }

  trackItem(_: number, i: DeadlineItem): number {
    return i.id;
  }

  // ── Éphéméride ──

  get todayDay(): string {
    return String(new Date().getDate()).padStart(2, '0');
  }

  get todayWeekday(): string {
    return new Date().toLocaleDateString('fr-FR', { weekday: 'long' });
  }

  get todayMonthLabel(): string {
    return new Date().toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' }).toUpperCase();
  }

  get todayLongLabel(): string {
    return new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric' });
  }

  /** Les 3 jours précédents : leurs feuilles s'arrachent à l'ouverture de la page. */
  get tearDays(): { day: string; weekday: string }[] {
    const now = new Date();
    return [1, 2, 3].map((k) => {
      const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - k);
      return { day: String(d.getDate()).padStart(2, '0'), weekday: d.toLocaleDateString('fr-FR', { weekday: 'long' }) };
    });
  }

  get weekLabel(): string {
    const end = new Date(this.weekStart.getFullYear(), this.weekStart.getMonth(), this.weekStart.getDate() + 6);
    const thisWeek = DeadlineCalendarComponent.iso(this.weekStart) === DeadlineCalendarComponent.iso(DeadlineCalendarComponent.mondayOf(new Date()));
    if (thisWeek) { return 'Cette semaine'; }
    const f = (d: Date) => d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
    return `Du ${f(this.weekStart)} au ${f(end)}`;
  }

  /** Première échéance à traiter : un retard d'abord, sinon la plus proche. */
  get nextItem(): DeadlineItem | null {
    return this.items.find((i) => i.state === 'late') || this.items.find((i) => i.state === 'soon' || i.state === 'todo') || null;
  }

  changeWeek(delta: number): void {
    this.weekStart = new Date(this.weekStart.getFullYear(), this.weekStart.getMonth(), this.weekStart.getDate() + delta * 7);
    this.selectedDate = null;
    this.buildWeek();
  }

  /** Espace avant une échéance dans la frise, proportionnel aux jours qui la séparent de la précédente. */
  gapBefore(index: number): number {
    if (index === 0) { return 0; }
    const list = this.listed;
    const days = Math.abs(list[index].daysLeft - list[index - 1].daysLeft);
    return Math.min(40, 8 + days * 3);
  }

  shortDue(i: DeadlineItem): string {
    if (i.state === 'done') { return 'Terminé'; }
    if (i.daysLeft < 0) { return `+${-i.daysLeft} j`; }
    if (i.daysLeft === 0) { return "Aujourd'hui"; }
    return `J-${i.daysLeft}`;
  }

  dayNumber(iso: string): string {
    return iso.slice(8, 10);
  }

  shortWeekday(iso: string): string {
    return DeadlineCalendarComponent.parse(iso).toLocaleDateString('fr-FR', { weekday: 'short' }).replace('.', '').toUpperCase();
  }

  private buildWeek(): void {
    const byDate = new Map<string, DeadlineItem[]>();
    this.items.forEach((i) => byDate.set(i.date, [...(byDate.get(i.date) || []), i]));
    this.week = [];
    for (let d = 0; d < 7; d++) {
      const day = new Date(this.weekStart.getFullYear(), this.weekStart.getMonth(), this.weekStart.getDate() + d);
      const iso = DeadlineCalendarComponent.iso(day);
      this.week.push({ date: iso, day: day.getDate(), inMonth: true, today: iso === this.todayIso, items: byDate.get(iso) || [] });
    }
  }

  private static mondayOf(d: Date): Date {
    const offset = (d.getDay() + 6) % 7;
    return new Date(d.getFullYear(), d.getMonth(), d.getDate() - offset);
  }

  private buildMonth(): void {
    const first = this.month;
    const offset = (first.getDay() + 6) % 7;            // lundi = 0
    const start = new Date(first.getFullYear(), first.getMonth(), 1 - offset);
    const byDate = new Map<string, DeadlineItem[]>();
    this.items.forEach((i) => byDate.set(i.date, [...(byDate.get(i.date) || []), i]));
    this.weeks = [];
    for (let w = 0; w < 6; w++) {
      const week: CalendarDay[] = [];
      for (let d = 0; d < 7; d++) {
        const day = new Date(start.getFullYear(), start.getMonth(), start.getDate() + w * 7 + d);
        const iso = DeadlineCalendarComponent.iso(day);
        week.push({ date: iso, day: day.getDate(), inMonth: day.getMonth() === first.getMonth(),
                    today: iso === this.todayIso, items: byDate.get(iso) || [] });
      }
      if (w >= 4 && !week.some((x) => x.inMonth)) { break; }
      this.weeks.push(week);
    }
  }

  private static iso(d: Date): string {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }

  private static parse(iso: string): Date {
    const [y, m, d] = iso.split('-').map(Number);
    return new Date(y, (m || 1) - 1, d || 1);
  }
}
