export interface Course {
  id: number;
  title: string;
  description: string;
  image?: string;
  category?: string;
  /** Nom libre de la catégorie quand « Autre » (OTHER) est choisi. */
  customCategory?: string | null;
  /** Libellé français de la catégorie (calculé par le backend). */
  categoryLabel?: string | null;
  /** Cours obligatoire pour les collaborateurs. */
  mandatory?: boolean;
  /** Date limite pour terminer le cours (AAAA-MM-JJ), facultative. */
  deadline?: string | null;
  createdAt?: string;
  stars?: number;
  creatorId?: number;
  creatorFullName?: string;
  creatorEmail?: string;
  /** Type de cours : EMPTY (vide), DOCUMENT (PDF + IA) ou VIDEO. */
  contentType?: CourseContentType;
  hasVideo?: boolean;
  videoOriginalName?: string | null;
  videoSize?: number | null;
}

export type CourseContentType = 'EMPTY' | 'DOCUMENT' | 'VIDEO';

/** Les trois façons de créer un cours (fenêtre « Nouveau cours »). */
export const COURSE_TYPES: { type: CourseContentType; title: string; description: string; icon: string }[] = [
  { type: 'EMPTY', title: 'Cours vide', icon: 'ni-single-copy-04',
    description: 'Rédigez vous-même les chapitres et les leçons, et ajoutez des images si vous le souhaitez.' },
  { type: 'DOCUMENT', title: 'Importer un cours', icon: 'ni-cloud-upload-96',
    description: 'Importez le support PDF : l\'IA en tire les diapositives, le résumé, les fiches et le quiz.' },
  { type: 'VIDEO', title: 'Importer une vidéo', icon: 'ni-button-play',
    description: 'Importez une vidéo de formation (MP4, WebM, MOV — 600 Mo maximum).' }
];

export interface Chapter {
  id: number;
  title: string;
  content: string;
  chapterOrder: number;
  createdAt?: string;
  courseId?: number;
}

/** Image ajoutée dans un chapitre d'un cours vide. */
export interface ChapterImage {
  id: number;
  chapterId: number;
  caption?: string | null;
  originalName?: string | null;
  size?: number | null;
}

export interface Lesson {
  id: number;
  title: string;
  description: string;
  orderIndex: number;
  durationMinutes: number;
  published: boolean;
  chapterId?: number;
  createdAt?: string;
  updatedAt?: string;
}

export const COURSE_CATEGORIES = [
  'COMPLIANCE',
  'RISK',
  'AML_KYC',
  'CREDIT',
  'CUSTOMER_SERVICE',
  'IT_SECURITY',
  'OTHER'
];

/** Libellés français des catégories de cours. */
export const COURSE_CATEGORY_LABELS: { [code: string]: string } = {
  COMPLIANCE: 'Conformité',
  RISK: 'Gestion des risques',
  AML_KYC: 'LBA / KYC',
  CREDIT: 'Crédit',
  CUSTOMER_SERVICE: 'Service client',
  IT_SECURITY: 'Sécurité informatique',
  OTHER: 'Autre'
};

/** Catégorie à afficher : nom libre pour « Autre », sinon le libellé français. */
export function courseCategoryLabel(course: Partial<Course> | null | undefined): string {
  if (!course) {
    return '';
  }
  if (course.categoryLabel) {
    return course.categoryLabel;
  }
  if (course.category === 'OTHER' && course.customCategory) {
    return course.customCategory;
  }
  return COURSE_CATEGORY_LABELS[course.category || 'OTHER'] || course.category || 'Autre';
}
