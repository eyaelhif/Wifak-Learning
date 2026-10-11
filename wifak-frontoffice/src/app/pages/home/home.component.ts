import { Component, OnInit } from '@angular/core';
import { AuthService } from '../../services/auth.service';
import { PointsService, PointsSummary } from '../../services/points.service';
import { CourseProgress, LearningProgressService } from '../../services/learning-progress.service';
import { CommunityService, Highlights } from '../../services/community.service';
import { HERO_PHOTO, coursePhoto } from '../../services/course-photo';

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
  readonly heroPhoto = HERO_PHOTO;

  particles = Array.from({ length: 20 }, (_, i) => ({
    left: `${(i * 53) % 100}%`,
    top: `${(i * 37) % 100}%`,
    delay: `${i * 0.2}s`
  }));

  constructor(
    private authService: AuthService,
    private pointsService: PointsService,
    private learningProgressService: LearningProgressService,
    private communityService: CommunityService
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
      next: (items) => (this.progress = items),
      error: () => (this.progress = [])
    });
    this.communityService.getHighlights().subscribe({
      next: (highlights) => (this.highlights = highlights),
      error: () => (this.highlights = null)
    });
    setTimeout(() => (this.animated = true), 300);
  }

  /** Couverture d'un des 6 meilleurs cours : photo sous un voile aux couleurs Wifak. */
  coverImage(category: string | null | undefined, index: number, image?: string | null): string {
    const photo = coursePhoto(category, index, image);
    return `linear-gradient(180deg, rgba(15, 28, 63, 0.05) 30%, rgba(15, 28, 63, 0.55) 100%), url('${photo}')`;
  }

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

  /** Points restants avant le niveau suivant. */
  get pointsToNext(): number | null {
    if (!this.points || this.points.level.nextMin === null || this.points.level.nextMin === undefined) {
      return null;
    }
    return Math.max(0, this.points.level.nextMin - this.points.total);
  }

  relativeDate(value: string): string {
    const date = new Date(value);
    const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const days = Math.round((startOfDay(new Date()) - startOfDay(date)) / 86400000);
    if (days <= 0) { return "aujourd'hui"; }
    if (days === 1) { return 'hier'; }
    return `il y a ${days} j`;
  }
}
