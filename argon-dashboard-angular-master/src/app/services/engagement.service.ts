import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';

import { API_BASE_URL } from './api.config';

/** Métadonnées du dernier calcul (models/engagement/results/metadata.json). */
export interface EngagementSummary {
  source: string;                 // « simulation », « mysql » ou un fichier CSV
  date: string;
  n_evenements: number;
  n_seances: number;
  n_apprenants: number;
  n_cours: number;
  n_diapositives_vues: number;
  simulation: boolean;
  /** Séances du jeu de test étiqueté (identifiants « demo-… »). */
  n_seances_demo?: number;
  attention?: {
    mode: 'entraine' | 'pre_entraine' | null;
    entraine_sur: string;
    n_etats: number;
    etats: string[];
  } | null;
  profils?: { mode?: 'entraine' | 'pre_entraine' | null; entraine_sur?: string; k: number; noms: { [k: string]: string } } | null;
  seuils?: { min_seances: number };
  entrainement_en_cours?: boolean;
  derniere_erreur?: string | null;
  /** Premier calcul en cours ou échoué : pas encore de résultats. */
  aucun_resultat?: boolean;
}

export interface EngagementCourse {
  course_id: number;
  course_title: string;
  n_seances: number;
  n_apprenants: number;
}

/** Une diapositive d'un cours : part des apprenants distraits. */
export interface SlideStat {
  slide_index: number;
  taux_distrait: number;          // 0 à 1
  temps_median_s: number;
  mots: number | null;
  n_vues: number;
}

export interface CourseEngagement {
  diapositives: SlideStat[];
  profils: { [profil: string]: number };
}

export interface EngagementSession {
  session_id: string;
  user_id: number;
  user_name: string;
  course_id: number;
  course_title: string;
  start: string;
  duree_min: number;
  nb_diapos: number;
  score_quiz: number | null;
  profil?: string | null;
  concentration?: number | null;  // 0 à 100
  decrochage_diapo?: number | null;
}

/** Une diapositive d'une séance, telle que décodée par le HMM. */
export interface SlideAttention {
  seq: number;
  slide_index: number;
  p_distrait: number;
  etat: 'A' | 'D';
  etat_detail: string;            // attentif, survol, autre onglet, inactif, lent
  duration_s: number;
  expected_s: number;
}

export interface SessionAttention {
  session: EngagementSession;
  diapositives: SlideAttention[];
}

/** Indice d'authenticité d'une formation terminée : a-t-elle été réellement suivie ? */
export interface AuthenticityRow {
  user_id: number;
  user_name?: string;
  course_id: number;
  course_title?: string;
  indice: number;                 // 0 à 100 (100 = tout à fait normal)
  niveau: 'fiable' | 'a_verifier' | 'douteux';
  raisons: string[];
  fin_quiz?: string | null;       // TERMINE, QUITTE, ONGLET
}

export interface AuthenticityResult {
  methode: string;                // isolation_forest, lof ou regles
  indice_alerte: number;
  date?: string;
  source?: string;
  n_formations?: number;
  message?: string;
  calcul_en_cours?: boolean;
  derniere_erreur?: string | null;
  formations: AuthenticityRow[];
}

/** Une méthode évaluée sur simulation (indice d'authenticité). */
export interface AuthenticityMethodEval {
  id: string;                     // regles, isolation_forest, lof
  label: string;
  retenue: boolean;
  pr_auc: number;
  ic: [number, number];           // IC 95 % de la PR AUC
  roc_auc: number;
  rappel: number;
  precision: number;
  fausses_alertes_experts: number;
  stabilite: number;
  par_proportion: { [prop: string]: number };
}

/** Évaluation de l'indice d'authenticité sur simulation (vérité connue). */
export interface AuthenticityEvaluation {
  date: string;
  source: string;
  protocole: { n_simulations: number; n_apprenants: number; proportions: number[];
               proportion_principale: number; precision_min: number; separation: string };
  methode_retenue: string;
  hasard: number;
  methodes: AuthenticityMethodEval[];
  gain_sur_regles: { moyenne: number; ic: [number, number]; significatif: boolean };
  rappel_par_mode: { cocheur: number; sauteur: number; absent: number };
  indice_alerte: number;
}

/** Profil V2 d'un apprenant (models/engagement/results/learners.json). */
export interface LearnerProfile {
  user_id: number;
  user_name?: string;
  profil: string;
  /** Code stable du profil (ACTIF, SUPERFICIEL, DISPERSE, PEU_ACTIF, ACTIF_APPROFONDI, MIXTE). */
  code?: string;
  statut: 'confirme' | 'provisoire' | 'ambigu';
  confiance: number;              // 0 à 1 : 1 - distance au profil ÷ distance au 2e profil
  profil_proche: string;
  n_seances: number;
  source: string;                 // reel | demonstration | simulation
  trajectoire: { points: { jusqu_au: string; profil: string }[]; tendance: string };
}

/** Composition d'un profil par source de données. */
export interface ProfileSource {
  n: number;
  composition: { [source: string]: number };
  artefact_probable: boolean;
  alerte: string | null;
}

/** Profils V2 : preuves, composition par source, apprenants. */
export interface ProfilesOverview {
  version: number;
  k: number | null;
  mode?: string | null;
  preuves: { [profil: string]: string };
  /** Code stable de chaque profil (absent dans les résultats calculés avant son ajout). */
  codes?: { [profil: string]: string };
  sources: { [profil: string]: ProfileSource };
  statuts: { [statut: string]: number };
  apprenants: LearnerProfile[];
  /** Apprenants et séances par source : reel / demonstration / simulation. */
  par_source?: { [source: string]: { apprenants: number; seances: number } };
  /** false tant qu'aucune trace d'employé réel n'a été analysée. */
  donnees_reelles?: boolean;
  /** Pourquoi les profils n'ont pas été recalculés (trop peu d'apprenants...). */
  raison?: string | null;
}

/** Engagement des apprenants (GET /api/engagement/..., relayé vers le service Python). */
@Injectable({ providedIn: 'root' })
export class EngagementService {
  private readonly url = `${API_BASE_URL}/engagement`;

  constructor(private http: HttpClient) {}

  /** Profils V2 (preuves, sources, apprenants). */
  profiles(): Observable<ProfilesOverview> {
    return this.http.get<ProfilesOverview>(`${this.url}/profiles`);
  }

  summary(): Observable<EngagementSummary> {
    return this.http.get<EngagementSummary>(`${this.url}/summary`);
  }

  courses(): Observable<EngagementCourse[]> {
    return this.http.get<EngagementCourse[]>(`${this.url}/courses`);
  }

  course(courseId: number): Observable<CourseEngagement> {
    return this.http.get<CourseEngagement>(`${this.url}/courses/${courseId}`);
  }

  courseSessions(courseId: number): Observable<EngagementSession[]> {
    return this.http.get<EngagementSession[]>(`${this.url}/courses/${courseId}/sessions`);
  }

  sessionAttention(sessionId: string): Observable<SessionAttention> {
    return this.http.get<SessionAttention>(`${this.url}/sessions/${encodeURIComponent(sessionId)}/attention`);
  }

  /** Indice d'authenticité des formations terminées (d'un cours, ou de tous). */
  authenticity(courseId?: number): Observable<AuthenticityResult> {
    let params = new HttpParams();
    if (courseId) {
      params = params.set('courseId', String(courseId));
    }
    return this.http.get<AuthenticityResult>(`${this.url}/authenticity`, { params });
  }

  /** Évaluation de l'indice d'authenticité sur simulation (PR AUC, rappel, précision...). */
  authenticityEvaluation(): Observable<AuthenticityEvaluation> {
    return this.http.get<AuthenticityEvaluation>(`${this.url}/authenticity/evaluation`);
  }

  /** Recalcule l'indice d'authenticité sur les données de la plateforme. */
  trainAuthenticity(): Observable<{ statut: string }> {
    return this.http.post<{ statut: string }>(`${this.url}/authenticity/train`, null);
  }

  /** Relance le calcul sur les données de la plateforme (table learning_events). */
  train(source: 'mysql' | 'simulation' = 'mysql'): Observable<{ statut: string }> {
    return this.http.post<{ statut: string }>(`${this.url}/train`, null, { params: { source } });
  }
}
