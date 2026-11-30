import { Component, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { ActivatedRoute } from '@angular/router';
import { finalize } from 'rxjs';
import { API_BASE_URL } from '../../services/api.config';
import { CourseReviewService } from '../../services/course-review.service';
import { LearningProgressService } from '../../services/learning-progress.service';
import { coursePhoto } from '../../services/course-photo';

export interface Course {
  id?: number;
  title: string;
  category: string;
  instructor: string;
  duration: string;
  difficulty: string;
  progress: number;
  rating: number;
  ratingCount?: number;
  gradient: string;
  description?: string;
  /** Résumé IA du cours (le même que dans la page « Validations » du backoffice). */
  summary?: string;
  /** Photo d'illustration (image du cours ou photo selon la catégorie). */
  photo?: string;
  /** EMPTY, DOCUMENT ou VIDEO */
  contentType?: string;
  /** Cours obligatoire pour les collaborateurs. */
  mandatory?: boolean;
  /** Date limite (AAAA-MM-JJ), facultative. */
  deadline?: string | null;
}

@Component({
  selector: 'app-courses',
  templateUrl: './courses.component.html',
  styleUrls: ['./courses.component.scss']
})
export class CoursesComponent implements OnInit {
  /** Page affichée dans la liste paginée. */
  page = 1;
  searchQuery = '';
  activeCategory = 'Tous';
  /** Onglet « Vidéos » : seulement les cours vidéo ; onglet « Cours » : tous les autres. */
  videoMode = false;
  /** Filtre « Obligatoires » : seulement les cours obligatoires. */
  onlyMandatory = false;
  loading = false;
  error = '';

  categories = ['Tous', 'Conformité', 'Gestion des risques', 'Finance', 'Management', 'Banque digitale', 'LBA / KYC'];

  allCourses: Course[] = [
    { title: 'Les essentiels de la LBA : détecter la criminalité financière', category: 'LBA / KYC', instructor: 'Dr Leila Bensalem', duration: '6 h 30', difficulty: 'Intermédiaire', progress: 62, rating: 4.9, gradient: 'linear-gradient(135deg, #0F1C3F, #9F2834)' },
    { title: 'Bâle III et adéquation des fonds propres', category: 'Gestion des risques', instructor: 'Karim Hadj', duration: '4 h 15', difficulty: 'Avancé', progress: 28, rating: 4.8, gradient: 'linear-gradient(135deg, #1e3a5f, #0F1C3F)' },
    { title: 'Les procédures KYC dans la banque moderne', category: 'Conformité', instructor: 'Sara Trabelsi', duration: '3 h 45', difficulty: 'Débutant', progress: 100, rating: 4.7, gradient: 'linear-gradient(135deg, #1F436A, #CF293E)' },
    { title: 'Entrée en relation digitale et e-KYC', category: 'Banque digitale', instructor: 'Yacine Mahmoudi', duration: '5 h 00', difficulty: 'Intermédiaire', progress: 45, rating: 4.9, gradient: 'linear-gradient(135deg, #1a2a5e, #1F436A)' },
    { title: 'Gestion de la trésorerie et de la liquidité', category: 'Finance', instructor: 'Nadia Cherif', duration: '7 h 20', difficulty: 'Avancé', progress: 12, rating: 4.6, gradient: 'linear-gradient(135deg, #0F1C3F, #2d4a8f)' },
    { title: 'Diriger des équipes bancaires de confiance', category: 'Management', instructor: 'Omar Riahi', duration: '2 h 50', difficulty: 'Débutant', progress: 0, rating: 4.8, gradient: 'linear-gradient(135deg, #9F2834, #CF293E)' },
  ];

  constructor(
    private http: HttpClient,
    private courseReviewService: CourseReviewService,
    private learningProgressService: LearningProgressService,
    private route: ActivatedRoute
  ) {
    this.videoMode = this.route.snapshot.data['mode'] === 'video';
    if (this.videoMode) {
      this.allCourses = [];
    }
  }

  ngOnInit(): void {
    this.loading = true;
    // Catalogue : uniquement les cours validés et publiés par un administrateur.
    this.http.get<any[]>(`${API_BASE_URL}/courses/published`).pipe(
      finalize(() => (this.loading = false))
    ).subscribe({
      next: courses => {
        this.allCourses = courses.map((course, index) => ({
          id: course.id,
          title: course.title,
          description: course.description,
          summary: this.cleanSummary(course.summary),
          category: String(course.category || 'Banque'),
          instructor: course.creatorFullName || 'Wifak Learning',
          duration: 'À votre rythme',
          difficulty: 'Intermédiaire',
          progress: 0,
          // Moyenne des avis des apprenants (0 = pas encore d'avis).
          rating: course.stars || 0,
          gradient: this.getGradient(index),
          photo: coursePhoto(course.category, index, course.image),
          contentType: course.contentType || 'DOCUMENT',
          mandatory: !!course.mandatory,
          deadline: course.deadline || null
        })).filter((c) => this.videoMode ? c.contentType === 'VIDEO' : c.contentType !== 'VIDEO');
        this.categories = ['Tous', ...Array.from(new Set(this.allCourses.map(course => course.category)))];
        this.loadRatingsAndProgress();
      },
      error: () => {
        this.error = 'Impossible de charger les cours. Vérifiez que le serveur est démarré.';
      }
    });
  }

  /**
   * Complète chaque carte avec la note moyenne des apprenants et la
   * progression réelle de l'utilisateur connecté dans ce cours.
   */
  private loadRatingsAndProgress(): void {
    this.courseReviewService.getAllRatings().subscribe({
      next: (ratings) => {
        const byId = new Map(ratings.map((r) => [r.courseId, r]));
        this.allCourses = this.allCourses.map((c) => {
          const r = c.id != null ? byId.get(c.id) : undefined;
          return { ...c, rating: r ? r.average : 0, ratingCount: r ? r.count : 0 };
        });
      },
      error: () => { /* les cartes restent affichées sans note */ }
    });
    this.learningProgressService.getMyProgress().subscribe({
      next: (items) => {
        const byId = new Map(items.map((p) => [p.courseId, p]));
        this.allCourses = this.allCourses.map((c) => {
          const p = c.id != null ? byId.get(c.id) : undefined;
          // Un cours ouvert mais pas encore avancé compte au moins 1 % :
          // le bouton devient « Continuer ».
          const progress = p ? (p.completed ? 100 : Math.max(1, Math.min(99, p.progress))) : 0;
          return { ...c, progress };
        });
      },
      error: () => { /* progression indisponible : boutons « Commencer le cours » */ }
    });
  }

  get mandatoryCount(): number {
    return this.allCourses.filter((c) => c.mandatory).length;
  }

  get filteredCourses(): Course[] {
    return this.allCourses.filter(c => {
      const matchCategory = (this.activeCategory === 'Tous' || c.category === this.activeCategory) &&
                            (!this.onlyMandatory || !!c.mandatory);
      const matchSearch = c.title.toLowerCase().includes(this.searchQuery.toLowerCase()) ||
                          c.instructor.toLowerCase().includes(this.searchQuery.toLowerCase());
      return matchCategory && matchSearch;
    });
  }

  /** Retire la mise en forme Markdown (titres, gras, puces) d'un résumé. */
  private cleanSummary(summary?: string | null): string {
    return (summary || '')
      .replace(/\*\*\s*En bref\s*:?\s*\*\*\s*:?/gi, '')
      .replace(/^#{1,6}\s+/gm, '')
      .replace(/\*\*/g, '')
      .replace(/^\s*[-*•]\s+/gm, '')
      .replace(/\s+/g, ' ')
      .trim();
  }

  /** Un résumé ouvert en entier (« Lire la suite ») par carte. */
  expanded: { [key: string]: boolean } = {};

  toggleSummary(course: Course, event: Event): void {
    event.stopPropagation();
    const key = String(course.id ?? course.title);
    this.expanded[key] = !this.expanded[key];
  }

  isExpanded(course: Course): boolean {
    return !!this.expanded[String(course.id ?? course.title)];
  }

  /** Fond d'une carte : photo du cours sous un dégradé aux couleurs Wifak. */
  thumbBackground(course: Course): string {
    if (!course.photo) {
      return course.gradient;
    }
    return `linear-gradient(160deg, rgba(15, 28, 63, 0.15) 0%, rgba(15, 28, 63, 0.55) 100%), url('${course.photo}') center / cover no-repeat`;
  }

  /** Bandeau « Cours à la une » : photo assombrie aux couleurs de la charte. */
  featuredImage(course: Course): string | null {
    return course.photo
      ? `linear-gradient(120deg, rgba(15, 28, 63, 0.95) 0%, rgba(31, 67, 106, 0.82) 55%, rgba(159, 40, 52, 0.55) 100%), url('${course.photo}')`
      : null;
  }

  getDifficultyColor(difficulty: string): string {
    switch (difficulty) {
      case 'Débutant': return '#22c55e';
      case 'Intermédiaire': return '#CF293E';
      case 'Avancé': return '#ef4444';
      default: return '#888';
    }
  }

  private getGradient(index: number): string {
    const gradients = [
      'linear-gradient(135deg, #0F1C3F, #9F2834)',
      'linear-gradient(135deg, #1e3a5f, #0F1C3F)',
      'linear-gradient(135deg, #1F436A, #CF293E)',
      'linear-gradient(135deg, #1a2a5e, #1F436A)',
      'linear-gradient(135deg, #0F1C3F, #2d4a8f)',
      'linear-gradient(135deg, #9F2834, #CF293E)'
    ];

    return gradients[index % gradients.length];
  }

  // ── Cartes-livres ──

  /** Icône Font Awesome de la couverture selon la catégorie (ou vidéo). */
  coverIcon(course: Course): string {
    if (course.contentType === 'VIDEO') { return 'fa-circle-play'; }
    const c = (course.category || '').toLowerCase();
    if (/(conform|compliance)/.test(c)) { return 'fa-shield-halved'; }
    if (/(lba|kyc|aml|blanchiment)/.test(c)) { return 'fa-magnifying-glass'; }
    if (/(risque|risk|crédit|credit)/.test(c)) { return 'fa-chart-line'; }
    if (/(finance|islam)/.test(c)) { return 'fa-layer-group'; }
    if (/(management|leader|client)/.test(c)) { return 'fa-user-group'; }
    if (/(digital|sécurit|securit|cyber|informatique)/.test(c)) { return 'fa-mobile-screen'; }
    return 'fa-book';
  }

  /** Libellé du bouton d'une carte. */
  actionLabel(course: Course): string {
    if (course.progress === 100) { return 'Revoir'; }
    if (course.progress > 0) { return 'Continuer'; }
    return this.videoMode || course.contentType === 'VIDEO' ? 'Regarder la vidéo' : 'Commencer le cours';
  }

  /** Nombre de cours obligatoires pas encore terminés. */
  get mandatoryLeft(): number {
    return this.allCourses.filter((c) => c.mandatory && c.progress < 100).length;
  }

  get inProgressCount(): number {
    return this.allCourses.filter((c) => c.progress > 0 && c.progress < 100).length;
  }

  /** Nombre de cours d'une catégorie (sommaire de l'en-tête). */
  countFor(category: string): number {
    return this.allCourses.filter((c) => c.category === category).length;
  }

  /** Vidéos : la dernière vidéo commencée et pas terminée (affichée dans l'écran de l'en-tête). */
  get resumeVideo(): Course | null {
    return this.allCourses.find((c) => c.progress > 0 && c.progress < 100) || null;
  }

  trackCourse(_: number, c: Course): string {
    return String(c.id ?? c.title);
  }
}
