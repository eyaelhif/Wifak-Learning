import { Component, OnInit } from '@angular/core';
import { HttpEventType } from '@angular/common/http';
import { ActivatedRoute, Router } from '@angular/router';

import {
  COURSE_CATEGORIES, COURSE_CATEGORY_LABELS, COURSE_TYPES, Course, CourseContentType
} from '../../../models/course.model';
import { CourseService } from '../../../services/course.service';

const VIDEO_TYPES = ['video/mp4', 'video/webm', 'video/ogg', 'video/quicktime'];
const MAX_VIDEO_BYTES = 600 * 1024 * 1024;

@Component({
  selector: 'app-course-form',
  templateUrl: './course-form.component.html',
  styleUrls: ['./course-form.component.scss']
})
export class CourseFormComponent implements OnInit {
  courseId?: number;
  categories = COURSE_CATEGORIES;
  readonly categoryLabels = COURSE_CATEGORY_LABELS;
  readonly courseTypes = COURSE_TYPES;
  saving = false;
  loading = false;
  error = '';
  submitted = false;

  // Type de cours choisi dans la fenêtre « Nouveau cours » (ou celui du cours modifié).
  contentType: CourseContentType = 'EMPTY';

  // Vidéo (cours de type « Vidéo »)
  videoFile: File | null = null;
  videoError = '';
  uploadProgress: number | null = null;
  existingVideo: { name?: string | null; size?: number | null } | null = null;
  dragOver = false;

  form = {
    title: '',
    description: '',
    image: '',
    category: 'COMPLIANCE',
    customCategory: '',
    mandatory: false,
    deadline: ''
  };

  /** Aujourd'hui (AAAA-MM-JJ) : une nouvelle date limite ne peut pas être passée. */
  readonly today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

  constructor(
    private route: ActivatedRoute,
    private router: Router,
    private courseService: CourseService
  ) {}

  ngOnInit(): void {
    const id = this.route.snapshot.paramMap.get('id');
    const type = (this.route.snapshot.queryParamMap.get('type') || '').toUpperCase();
    if (type === 'DOCUMENT' || type === 'VIDEO' || type === 'EMPTY') {
      this.contentType = type as CourseContentType;
    }
    if (id) {
      this.courseId = Number(id);
      this.loadCourse(this.courseId);
    }
  }

  get typeInfo() {
    return this.courseTypes.find((t) => t.type === this.contentType) || this.courseTypes[0];
  }

  setType(type: CourseContentType): void {
    this.contentType = type;
    this.error = '';
  }

  /** « Autre » choisi : une case apparaît pour saisir la catégorie du cours. */
  get isOther(): boolean {
    return this.form.category === 'OTHER';
  }

  get customCategoryMissing(): boolean {
    return this.isOther && !this.form.customCategory.trim();
  }

  get submitLabel(): string {
    if (this.saving) {
      return this.uploadProgress !== null ? `Envoi de la vidéo… ${this.uploadProgress} %` : 'Enregistrement…';
    }
    switch (this.contentType) {
      case 'DOCUMENT': return 'Enregistrer et importer le PDF';
      case 'VIDEO': return this.courseId ? 'Enregistrer' : 'Créer le cours et envoyer la vidéo';
      default: return 'Enregistrer et ouvrir le studio';
    }
  }

  // ── Vidéo ──
  onVideoSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.pickVideo(input.files && input.files[0] ? input.files[0] : null);
    input.value = '';
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    this.dragOver = false;
    const file = event.dataTransfer?.files?.[0] || null;
    this.pickVideo(file);
  }

  private pickVideo(file: File | null): void {
    this.videoError = '';
    if (!file) {
      return;
    }
    if (!VIDEO_TYPES.includes(file.type)) {
      this.videoError = 'Format non accepté : choisissez une vidéo MP4, WebM, OGG ou MOV.';
      return;
    }
    if (file.size > MAX_VIDEO_BYTES) {
      this.videoError = 'La vidéo dépasse 600 Mo.';
      return;
    }
    this.videoFile = file;
  }

  removeVideo(): void {
    this.videoFile = null;
  }

  formatSize(bytes?: number | null): string {
    if (!bytes) {
      return '';
    }
    const mb = bytes / (1024 * 1024);
    return mb >= 1 ? `${mb.toLocaleString('fr-FR', { maximumFractionDigits: 1 })} Mo` : `${Math.round(bytes / 1024)} Ko`;
  }

  // ── Enregistrement ──
  save(): void {
    this.submitted = true;
    this.error = '';
    if (this.form.title.trim().length < 3) {
      this.error = 'Le titre doit contenir au moins 3 caractères.';
      return;
    }
    if (this.form.description.trim().length < 10) {
      this.error = 'La description doit contenir au moins 10 caractères.';
      return;
    }
    if (this.customCategoryMissing) {
      this.error = 'Vous avez choisi « Autre » : précisez la catégorie du cours.';
      return;
    }
    if (this.contentType === 'VIDEO' && !this.videoFile && !this.existingVideo) {
      this.error = 'Choisissez la vidéo du cours.';
      return;
    }

    this.saving = true;
    const payload = {
      ...this.form,
      customCategory: this.isOther ? this.form.customCategory.trim() : null,
      deadline: this.form.deadline || null,
      contentType: this.contentType
    };
    const request = this.courseId
      ? this.courseService.updateCourse(this.courseId, payload)
      : this.courseService.createCourse(payload);

    request.subscribe({
      next: (course) => {
        this.courseId = course.id;
        if (this.contentType === 'VIDEO' && this.videoFile) {
          this.uploadVideo(course);
        } else {
          this.goNext(course);
        }
      },
      error: (err) => {
        this.error = err?.error?.message || 'Impossible d\'enregistrer le cours. Vérifiez le titre, la description et la catégorie.';
        this.saving = false;
      }
    });
  }

  private uploadVideo(course: Course): void {
    this.uploadProgress = 0;
    this.courseService.uploadVideo(course.id, this.videoFile as File).subscribe({
      next: (event) => {
        if (event.type === HttpEventType.UploadProgress && event.total) {
          this.uploadProgress = Math.round((100 * event.loaded) / event.total);
        } else if (event.type === HttpEventType.Response) {
          this.uploadProgress = 100;
          this.goNext(course);
        }
      },
      error: (err) => {
        // Le cours est créé : on reste sur la page pour réessayer l'envoi.
        this.saving = false;
        this.uploadProgress = null;
        this.error = err?.status === 413
          ? 'La vidéo est trop volumineuse (600 Mo maximum).'
          : (err?.error?.message || 'Le cours est enregistré mais l\'envoi de la vidéo a échoué : réessayez.');
      }
    });
  }

  /** Après l'enregistrement : studio (vide / document) ou détails (vidéo). */
  private goNext(course: Course): void {
    if (this.contentType === 'VIDEO') {
      this.router.navigate(['/admin/courses', course.id, 'details']);
    } else if (this.contentType === 'DOCUMENT') {
      this.router.navigate(['/admin/courses', course.id, 'studio'], { queryParams: { import: 'pdf' } });
    } else {
      this.router.navigate(['/admin/courses', course.id, 'studio']);
    }
  }

  private loadCourse(id: number): void {
    this.loading = true;
    this.courseService.getCourse(id).subscribe({
      next: (course) => {
        this.form = {
          title: course.title,
          description: course.description,
          image: course.image || '',
          category: course.category || 'OTHER',
          customCategory: course.customCategory || '',
          mandatory: !!course.mandatory,
          deadline: course.deadline || ''
        };
        this.contentType = course.contentType || 'EMPTY';
        this.existingVideo = course.hasVideo ? { name: course.videoOriginalName, size: course.videoSize } : null;
        this.loading = false;
      },
      error: () => {
        this.error = 'Impossible de charger le cours.';
        this.loading = false;
      }
    });
  }
}
