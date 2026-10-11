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

export interface Flashcard {
  question: string;
  answer: string;
  difficulty: string;
  source?: string | null;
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
  flashcards: Flashcard[];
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
