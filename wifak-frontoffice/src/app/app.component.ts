import { Component } from '@angular/core';
import { NavigationEnd, Router } from '@angular/router';
import { filter } from 'rxjs';
import { QuizLockService } from './services/quiz-lock.service';

@Component({
  selector: 'app-root',
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.scss']
})
export class AppComponent {
  title = 'wifak-frontoffice';

  /**
   * Assistant IA des cours (bouton à droite) : affiché sur le catalogue des
   * cours ET dans chaque cours ouvert (lecture, vidéo, analyse IA).
   */
  showCourseAssistant = false;

  /** Pendant un quiz, l'assistant IA est masqué (il ne doit pas aider à répondre). */
  quizActive = false;

  constructor(router: Router, quizLock: QuizLockService) {
    quizLock.active$.subscribe((active) => (this.quizActive = active));
    router.events.pipe(filter((e): e is NavigationEnd => e instanceof NavigationEnd)).subscribe((e: NavigationEnd) => {
      const path = e.urlAfterRedirects.split(/[?#]/)[0];
      this.showCourseAssistant = path === '/frontoffice/courses' || path.startsWith('/frontoffice/courses/');
    });
  }
}
