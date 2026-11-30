export interface TextBlock {
  type: string;
  title?: string | null;
  content: string;
  page?: number | null;
  confidence?: number | null;
  images?: string[];
  indent_level?: number;
  is_bold?: boolean;
  marker?: string | null;
  bold_ranges?: [number, number][];
  // Disposition d'origine : les blocs partageant un meme `layout_row` etaient
  // cote a cote dans le PDF et doivent etre rendus sur une meme rangee, dans
  // l'ordre de `layout_col`. `layout_width` = part de largeur de page occupee.
  layout_row?: number | null;
  layout_col?: number | null;
  // Taille et alignement d'origine d'un visuel, en fractions de la largeur de
  // page : permettent de l'afficher a la taille et a l'emplacement qu'il avait
  // dans le PDF, au lieu d'etirer et de centrer toutes les images pareil.
  layout_width?: number | null;
  layout_left?: number | null;
}

export interface CourseChapter {
  title: string;
  order: number;
  summary?: string | null;
  content: string;
  subchapters: CourseChapter[];
  important_points: string[];
  images?: string[];
}

export interface QuizQuestion {
  question: string;
  options: string[];
  correct_answer: string;
  explanation: string;
  difficulty: string;
}

export interface CourseAnalysis {
  course_id: string;
  source_course_id?: string | null;
  status: 'COMPLETED' | 'FAILED';
  title: string;
  language: string;
  confidence: number;
  short_summary: string;
  detailed_summary: string;
  keywords: string[];
  chapters: CourseChapter[];
  definitions: TextBlock[];
  lists: TextBlock[];
  tables: TextBlock[];
  examples: TextBlock[];
  important_concepts: string[];
  quiz: QuizQuestion[];
  structured_content: TextBlock[];
  metadata: Record<string, any>;
  created_at: string;
}

export interface AskResponse {
  course_id: string;
  question: string;
  answer: string;
  sources: TextBlock[];
}

/** Cours cité par l'assistant du catalogue (id du cours dans la base + titre). */
export interface PlatformCourseLink {
  course_id?: number | string | null;
  python_course_id?: string | null;
  title?: string | null;
}

/** Passage source d'une réponse de l'assistant du catalogue, avec son cours. */
export interface PlatformSource extends TextBlock {
  course_id?: number | string | null;
  course_title?: string | null;
}

/** Réponse de l'assistant du catalogue (questions sur tous les cours publiés). */
export interface PlatformAskResponse {
  question: string;
  answer: string;
  found: boolean;
  /** llm | extractive | catalog | not_found | no_course */
  mode: string;
  course?: PlatformCourseLink | null;
  sources: PlatformSource[];
  related: PlatformCourseLink[];
}

/**
 * Événement d'une réponse EN DIRECT de l'assistant (flux NDJSON : un objet JSON par ligne).
 * - status : intention comprise par l'agent (cours, catalogue, progression…) ;
 * - course : cours qui répond (assistant du catalogue) ;
 * - reset  : nouvelle rédaction, effacer le texte affiché ;
 * - draft  : ligne en cours d'écriture (pas encore vérifiée) ;
 * - line   : ligne terminée et vérifiée dans le cours ;
 * - drop   : ligne terminée mais non fondée sur le cours, retirée ;
 * - final  : réponse finale vérifiée (mêmes champs que la réponse classique) ;
 * - error  : erreur.
 */
export interface ChatStreamEvent {
  type: 'status' | 'course' | 'reset' | 'draft' | 'line' | 'drop' | 'final' | 'error';
  text?: string;
  message?: string;
  course?: PlatformCourseLink | null;
  // champs de la réponse finale (type « final »)
  answer?: string;
  found?: boolean;
  mode?: string;
  intent?: string;
  sources?: PlatformSource[];
  related?: PlatformCourseLink[];
}

export interface SearchResponse {
  course_id: string;
  query: string;
  results: TextBlock[];
}

export interface CourseAiAnalysisRecord {
  id: number;
  courseId: number;
  pythonCourseId: string;
  status: string;
  title: string;
  language: string;
  confidence: number;
  shortSummary: string;
  detailedSummary: string;
  vectorIndexed: boolean;
  analysis: CourseAnalysis;
  createdAt: string;
  updatedAt: string;
}
