import { Injectable } from '@angular/core';
import { BehaviorSubject } from 'rxjs';

/**
 * Quiz en cours : pendant le quiz, l'assistant IA est masqué dans toute
 * l'application (il ne doit pas aider à répondre).
 */
@Injectable({ providedIn: 'root' })
export class QuizLockService {
  private readonly active = new BehaviorSubject<boolean>(false);
  readonly active$ = this.active.asObservable();

  set(value: boolean): void {
    if (this.active.value !== value) { this.active.next(value); }
  }

  get isActive(): boolean {
    return this.active.value;
  }
}
