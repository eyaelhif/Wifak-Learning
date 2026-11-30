import { Component, HostListener, OnInit } from '@angular/core';
import { Router } from '@angular/router';

import { COURSE_TYPES, Course, CourseContentType, courseCategoryLabel } from '../../../models/course.model';
import { AuthService } from '../../../services/auth.service';
import { CourseRating, CourseService } from '../../../services/course.service';

@Component({
  selector: 'app-course-list',
  templateUrl: './course-list.component.html',
  styleUrls: ['./course-list.component.scss']
})
export class CourseListComponent implements OnInit {
  /** Page affichée dans la liste paginée. */
  page = 1;
  courses: Course[] = [];
  loading = false;
  error = '';
  success = '';
  search = '';
  // Note moyenne de chaque cours, calculée à partir des avis des apprenants.
  ratings: { [courseId: number]: CourseRating } = {};
  // Statut de publication (brouillon, en attente, publié…) de chaque cours.
  statuses: { [courseId: string]: string } = {};
  readonly starValues = [1, 2, 3, 4, 5];
  deletingId: number | null = null;

  constructor(private courseService: CourseService, private authService: AuthService, private router: Router) {}

  chooseType(type: CourseContentType): void {
    this.typePickerOpen = false;
    this.router.navigate(['/admin/courses/new'], { queryParams: { type } });
  }

  @HostListener('document:keydown.escape')
  closePicker(): void {
    this.typePickerOpen = false;
  }

  /** Libellé court du type de cours (colonne « Cours »). */
  typeLabel(course: Course): string {
    switch (course.contentType) {
      case 'VIDEO': return 'Vidéo';
      case 'DOCUMENT': return 'Document';
      default: return 'Cours vide';
    }
  }

  reportId: number | null = null;
  // Fenêtre « Nouveau cours » : cours vide, document ou vidéo.
  typePickerOpen = false;
  readonly courseTypes = COURSE_TYPES;

  // ── Droits : l'administrateur, l'auteur du cours ou une permission dédiée ──
  // Administrateur = rôle ADMIN ou profil ADMIN : il voit tous les cours ;
  // les autres ne voient que leurs propres cours (filtré aussi côté serveur).
  get isAdmin(): boolean {
    const me = this.authService.getCurrentUser();
    if ((me?.role || '').toUpperCase() === 'ADMIN') {
      return true;
    }
    return (me?.profils || []).some((p) => ['ADMIN', 'ADMINISTRATEUR'].includes((p || '').trim().toUpperCase()));
  }

  get canCreate(): boolean {
    return this.isAdmin || this.authService.hasAnyPermission(['MANAGE_USERS', 'VALIDATE_CONTENT', 'GENERATE_AI_CONTENT', 'CREATE_COURSE']);
  }

  private isCreator(course: Course): boolean {
    const me = this.authService.getCurrentUser();
    return !!me && course.creatorId === me.id;
  }

  canEdit(course: Course): boolean {
    return this.isAdmin || this.isCreator(course)
      || this.authService.hasAnyPermission(['MANAGE_USERS', 'VALIDATE_CONTENT', 'EDIT_COURSE']);
  }

  canDelete(course: Course): boolean {
    return this.isAdmin || this.isCreator(course)
      || this.authService.hasAnyPermission(['MANAGE_USERS', 'DELETE_COURSE']);
  }

  categoryOf(course: Course): string {
    return courseCategoryLabel(course);
  }

  ngOnInit(): void {
    this.loadCourses();
  }

  get filteredCourses(): Course[] {
    const value = this.search.toLowerCase().trim();
    const byStatus = this.courses.filter((course) => this.matchesStatusFilter(course));
    if (!value) {
      return byStatus;
    }
    return byStatus.filter((course) =>
      [course.title, course.description, this.categoryOf(course), course.creatorFullName]
        .join(' ')
        .toLowerCase()
        .includes(value)
    );
  }

  get publishedSignal(): number {
    return this.courses.filter((course) => {
      const rating = this.ratingOf(course);
      return rating.count > 0 && rating.average >= 4;
    }).length;
  }

  statusOf(course: Course): string {
    return this.statuses[String(course.id)] || 'DRAFT';
  }

  statusLabel(status: string): string {
    switch (status) {
      case 'PENDING_REVIEW': return 'En attente';
      case 'PUBLISHED': return 'Publié';
      case 'CHANGES_REQUESTED': return 'À modifier';
      case 'REJECTED': return 'Refusé';
      default: return 'Brouillon';
    }
  }

  ratingOf(course: Course): CourseRating {
    return this.ratings[course.id] || { courseId: course.id, average: 0, count: 0 };
  }

  loadRatings(): void {
    this.courseService.getCourseRatings().subscribe({
      next: (ratings) => {
        this.ratings = {};
        ratings.forEach((r) => (this.ratings[r.courseId] = r));
      },
      error: () => (this.ratings = {})
    });
  }

  loadCourses(): void {
    this.loading = true;
    this.error = '';
    this.courseService.getCourses().subscribe({
      next: (courses) => {
        // Sécurité supplémentaire : un non-administrateur ne garde que ses cours.
        this.courses = this.isAdmin ? courses : courses.filter((course) => this.isCreator(course));
        this.loading = false;
        this.loadRatings();
        this.courseService.getPublicationStatuses().subscribe({
          next: (statuses) => (this.statuses = statuses),
          error: () => (this.statuses = {})
        });
      },
      error: () => {
        this.error = 'Impossible de charger les cours.';
        this.loading = false;
      }
    });
  }

  /** Télécharge le rapport PDF du cours (destiné au département RH). */
  downloadReport(course: Course): void {
    this.error = '';
    this.reportId = course.id;
    this.courseService.downloadCourseReport(course.id).subscribe({
      next: (blob) => {
        this.reportId = null;
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `rapport-cours-${course.id}-${this.slug(course.title)}.pdf`;
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      },
      error: (err) => {
        this.reportId = null;
        this.error = err?.status === 403
          ? 'Vous n\'avez pas accès au rapport de ce cours.'
          : 'Impossible de générer le rapport PDF.';
      }
    });
  }

  private slug(value: string): string {
    return (value || 'cours').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'cours';
  }

  deleteCourse(course: Course): void {
    if (!confirm(`Supprimer définitivement le cours « ${course.title} » ?`)) {
      return;
    }

    this.success = '';
    this.error = '';
    this.deletingId = course.id;
    this.courseService.deleteCourse(course.id).subscribe({
      next: () => {
        this.deletingId = null;
        this.success = `Le cours « ${course.title} » a été supprimé.`;
        this.loadCourses();
      },
      error: (err) => {
        this.deletingId = null;
        this.error = err?.error?.message || 'Impossible de supprimer le cours.';
      }
    });
  }

  // ═════════ Affichage « Icônes rondes » (aides d'affichage uniquement) ═════════

  /** Filtre par statut : all, PUBLISHED, PENDING_REVIEW, CHANGES_REQUESTED, DRAFT, MANDATORY. */
  statusFilter = 'all';

  readonly statusFilters = [
    { key: 'all', label: 'Tous' },
    { key: 'PUBLISHED', label: 'Publiés' },
    { key: 'PENDING_REVIEW', label: 'En attente' },
    { key: 'CHANGES_REQUESTED', label: 'À modifier' },
    { key: 'DRAFT', label: 'Brouillons' },
    { key: 'MANDATORY', label: 'Obligatoires' }
  ];

  setStatusFilter(key: string): void {
    this.statusFilter = key;
    this.page = 1;
  }

  private matchesStatusFilter(course: Course): boolean {
    if (this.statusFilter === 'all') { return true; }
    if (this.statusFilter === 'MANDATORY') { return !!course.mandatory; }
    return this.statusOf(course) === this.statusFilter;
  }

  filterCount(key: string): number {
    if (key === 'all') { return this.courses.length; }
    if (key === 'MANDATORY') { return this.mandatoryCount; }
    return this.courses.filter((c) => this.statusOf(c) === key).length;
  }

  isVideo(course: Course): boolean {
    return course.contentType === 'VIDEO' || !!course.hasVideo;
  }

  get videoCount(): number {
    return this.courses.filter((c) => this.isVideo(c)).length;
  }

  get textCount(): number {
    return this.courses.length - this.videoCount;
  }

  get categoryStats(): { label: string; count: number }[] {
    const map: { [label: string]: number } = {};
    this.courses.forEach((c) => {
      const label = this.categoryOf(c) || 'Autre';
      map[label] = (map[label] || 0) + 1;
    });
    return Object.keys(map).map((label) => ({ label, count: map[label] })).sort((a, b) => b.count - a.count);
  }

  private readonly palette = ['#14355E', '#CE2A3D', '#7A1E2B', '#1C4E8B', '#3B7AC4', '#0A1A2F', '#808C8C', '#2A62A6'];

  dotColor(index: number): string {
    return this.palette[index % this.palette.length];
  }

  get mandatoryCount(): number {
    return this.courses.filter((c) => c.mandatory).length;
  }

  /** Cours obligatoire dont l'échéance (à venir) est la plus proche. */
  get nextDeadlineCourse(): Course | null {
    const upcoming = this.courses
      .filter((c) => c.mandatory && c.deadline && this.daysUntil(c.deadline) >= 0)
      .sort((a, b) => (a.deadline || '').localeCompare(b.deadline || ''));
    return upcoming[0] || null;
  }

  private startOfDay(d: Date): number {
    return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  }

  daysUntil(value?: string | null): number {
    if (!value) { return 0; }
    return Math.round((this.startOfDay(new Date(value)) - this.startOfDay(new Date())) / 86400000);
  }

  private daysSince(value?: string): number | null {
    if (!value) { return null; }
    return Math.round((this.startOfDay(new Date()) - this.startOfDay(new Date(value))) / 86400000);
  }

  get addedToday(): Course[] {
    return this.courses.filter((c) => this.daysSince(c.createdAt) === 0);
  }

  get addedThisWeek(): number {
    return this.courses.filter((c) => {
      const d = this.daysSince(c.createdAt);
      return d !== null && d < 7;
    }).length;
  }

  /** Étape de la frise : 0 brouillon, 1 en attente / à modifier / refusé, 2 publié. */
  stepOf(course: Course): number {
    const s = this.statusOf(course);
    return s === 'PUBLISHED' ? 2 : s === 'DRAFT' ? 0 : 1;
  }

  statusColor(status: string): string {
    switch (status) {
      case 'PUBLISHED': return '#1F9D55';
      case 'PENDING_REVIEW': return '#E0A030';
      case 'CHANGES_REQUESTED': return '#CE2A3D';
      case 'REJECTED': return '#7A1E2B';
      default: return '#808C8C';
    }
  }

  readonly steps = [0, 1, 2];
}
