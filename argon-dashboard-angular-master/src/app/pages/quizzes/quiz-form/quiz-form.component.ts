import { Component, OnInit } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';

import { Course } from '../../../models/course.model';
import { CourseService, ManualQuizPayload, QuestionType } from '../../../services/course.service';

interface OptionForm { text: string; correct: boolean; }
interface QuestionForm { text: string; type: QuestionType; points: number; options: OptionForm[]; }

/**
 * Saisie d'un quiz manuel : le formateur écrit lui-même les questions,
 * leurs options et la ou les bonnes réponses. Le quiz est enregistré par
 * POST /api/quizzes (QuizService côté Spring), avec ses questions.
 */
@Component({
  selector: 'app-quiz-form',
  templateUrl: './quiz-form.component.html',
  styleUrls: ['./quiz-form.component.scss']
})
export class QuizFormComponent implements OnInit {
  courses: Course[] = [];
  courseId: number | null = null;
  title = '';
  description = '';
  passingScore = 50;
  timeLimitMinutes: number | null = null;
  questions: QuestionForm[] = [];

  loading = true;
  saving = false;
  error = '';

  readonly types: { value: QuestionType; label: string }[] = [
    { value: 'SINGLE_CHOICE', label: 'Choix unique' },
    { value: 'MULTIPLE_CHOICE', label: 'Choix multiple' },
    { value: 'TRUE_FALSE', label: 'Vrai / Faux' }
  ];

  constructor(private route: ActivatedRoute, private router: Router, private courseService: CourseService) {}

  ngOnInit(): void {
    const fromQuery = Number(this.route.snapshot.queryParamMap.get('courseId'));
    this.courseId = fromQuery > 0 ? fromQuery : null;
    this.addQuestion();
    this.courseService.getMyCourses().subscribe({
      next: courses => { this.courses = courses; this.loading = false; },
      error: () => { this.error = 'Impossible de charger vos cours.'; this.loading = false; }
    });
  }

  addQuestion(): void {
    this.questions.push({ text: '', type: 'SINGLE_CHOICE', points: 1,
      options: [{ text: '', correct: true }, { text: '', correct: false }] });
  }

  removeQuestion(index: number): void {
    this.questions.splice(index, 1);
  }

  addOption(question: QuestionForm): void {
    question.options.push({ text: '', correct: false });
  }

  removeOption(question: QuestionForm, index: number): void {
    question.options.splice(index, 1);
  }

  /** Vrai / Faux : deux options fixes ; les autres types gardent leurs options. */
  changeType(question: QuestionForm, type: QuestionType): void {
    question.type = type;
    if (type === 'TRUE_FALSE') {
      question.options = [{ text: 'Vrai', correct: true }, { text: 'Faux', correct: false }];
    } else if (type === 'SINGLE_CHOICE') {
      const first = question.options.findIndex(o => o.correct);
      question.options.forEach((o, i) => o.correct = i === (first < 0 ? 0 : first));
    }
  }

  /** Choix unique et Vrai / Faux : une seule bonne réponse ; choix multiple : on coche librement. */
  markCorrect(question: QuestionForm, index: number): void {
    if (question.type === 'MULTIPLE_CHOICE') {
      question.options[index].correct = !question.options[index].correct;
    } else {
      question.options.forEach((o, i) => o.correct = i === index);
    }
  }

  private validate(): string {
    if (!this.courseId) { return 'Choisissez le cours du quiz.'; }
    if (!this.title.trim()) { return 'Donnez un titre au quiz.'; }
    if (this.passingScore < 0 || this.passingScore > 100) { return 'Le seuil de réussite doit être entre 0 et 100 %.'; }
    if (!this.questions.length) { return 'Ajoutez au moins une question.'; }
    for (let i = 0; i < this.questions.length; i++) {
      const q = this.questions[i];
      const n = i + 1;
      if (!q.text.trim()) { return `La question ${n} n'a pas d'énoncé.`; }
      if (q.options.length < 2) { return `La question ${n} doit avoir au moins deux options.`; }
      if (q.options.some(o => !o.text.trim())) { return `Une option de la question ${n} est vide.`; }
      if (!q.options.some(o => o.correct)) { return `Cochez la bonne réponse de la question ${n}.`; }
    }
    return '';
  }

  save(): void {
    this.error = this.validate();
    if (this.error || this.saving) { return; }
    const payload: ManualQuizPayload = {
      title: this.title.trim(),
      description: this.description.trim() || undefined,
      courseId: this.courseId as number,
      passingScore: this.passingScore,
      timeLimitMinutes: this.timeLimitMinutes || null,
      active: true,
      questions: this.questions.map((q, i) => ({
        text: q.text.trim(), type: q.type, points: q.points || 1, orderIndex: i + 1,
        options: q.options.map(o => ({ text: o.text.trim(), correct: o.correct }))
      }))
    };
    this.saving = true;
    this.courseService.createManualQuiz(payload).subscribe({
      next: () => this.router.navigate(['/admin/courses', this.courseId, 'details'], { queryParams: { tab: 'manual' } }),
      error: err => {
        this.saving = false;
        this.error = err?.error?.message || "Le quiz n'a pas pu être enregistré.";
      }
    });
  }

  cancel(): void {
    if (this.courseId) {
      this.router.navigate(['/admin/courses', this.courseId, 'details']);
    } else {
      this.router.navigate(['/admin/courses']);
    }
  }
}
