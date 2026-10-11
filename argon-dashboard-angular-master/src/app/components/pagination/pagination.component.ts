import { Component, EventEmitter, Input, Output, Pipe, PipeTransform } from '@angular/core';

/**
 * Pagination réutilisable pour les longues listes du backoffice.
 *
 * Utilisation :
 *   <tr *ngFor="let u of users | paginate:page:pageSize">...</tr>
 *   <app-pagination [total]="users.length" [(page)]="page" [pageSize]="pageSize"></app-pagination>
 *
 * Le composant ne s'affiche que s'il y a plus d'une page.
 */
@Component({
  selector: 'app-pagination',
  template: `
    <nav class="wl-pager" *ngIf="total > pageSize" aria-label="Pagination">
      <span class="wl-pager-info">{{ from }}–{{ to }} sur {{ total }} {{ label }}</span>
      <div class="wl-pager-pages">
        <button type="button" class="wl-pager-btn" [disabled]="current === 1" (click)="go(current - 1)" aria-label="Page précédente">‹</button>
        <ng-container *ngFor="let p of pages">
          <span class="wl-pager-gap" *ngIf="p === 0">…</span>
          <button type="button" *ngIf="p !== 0" class="wl-pager-btn" [class.active]="p === current"
                  [attr.aria-current]="p === current ? 'page' : null" (click)="go(p)">{{ p }}</button>
        </ng-container>
        <button type="button" class="wl-pager-btn" [disabled]="current === pageCount" (click)="go(current + 1)" aria-label="Page suivante">›</button>
      </div>
    </nav>
  `,
  styles: [`
    .wl-pager { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: .75rem;
      padding: .9rem 1.25rem; border-top: 1px solid #e9ecef; }
    .wl-pager-info { font-size: .8rem; color: #697071; }
    .wl-pager-pages { display: flex; align-items: center; gap: .3rem; flex-wrap: wrap; }
    .wl-pager-btn { min-width: 2rem; height: 2rem; padding: 0 .55rem; border-radius: .5rem; border: 1px solid #d1dae8;
      background: #fff; color: #1f436a; font-size: .8rem; font-weight: 600; cursor: pointer; transition: all .15s ease; }
    .wl-pager-btn:hover:not(:disabled):not(.active) { background: #eef3fa; border-color: #98abc7; }
    .wl-pager-btn.active { background: #1c4e8b; border-color: #1c4e8b; color: #fff; box-shadow: 0 4px 10px rgba(28, 78, 139, .25); }
    .wl-pager-btn:disabled { opacity: .4; cursor: default; }
    .wl-pager-btn:focus-visible { outline: 2px solid #5f86bd; outline-offset: 2px; }
    .wl-pager-gap { padding: 0 .25rem; color: #808b8c; }
  `]
})
export class PaginationComponent {
  @Input() total = 0;
  @Input() page = 1;
  @Input() pageSize = 10;
  /** Mot affiché après le total, par exemple « cours » ou « utilisateurs ». */
  @Input() label = '';
  @Output() pageChange = new EventEmitter<number>();

  get pageCount(): number {
    return Math.max(1, Math.ceil(this.total / this.pageSize));
  }

  /** Page affichée (corrigée si la liste a rétréci après un filtre). */
  get current(): number {
    return Math.min(Math.max(1, this.page || 1), this.pageCount);
  }

  get from(): number {
    return this.total === 0 ? 0 : (this.current - 1) * this.pageSize + 1;
  }

  get to(): number {
    return Math.min(this.total, this.current * this.pageSize);
  }

  /** Numéros de pages à afficher ; 0 représente « … ». */
  get pages(): number[] {
    const count = this.pageCount;
    const cur = this.current;
    if (count <= 7) {
      return Array.from({ length: count }, (_, i) => i + 1);
    }
    const result: number[] = [1];
    const start = Math.max(2, cur - 1);
    const end = Math.min(count - 1, cur + 1);
    if (start > 2) { result.push(0); }
    for (let p = start; p <= end; p++) { result.push(p); }
    if (end < count - 1) { result.push(0); }
    result.push(count);
    return result;
  }

  go(target: number): void {
    const next = Math.min(Math.max(1, target), this.pageCount);
    if (next !== this.current) {
      this.page = next;
      this.pageChange.emit(next);
    }
  }
}

/** Renvoie uniquement les éléments de la page demandée (la page est corrigée si elle dépasse). */
@Pipe({ name: 'paginate' })
export class PaginatePipe implements PipeTransform {
  transform<T>(items: T[] | null | undefined, page = 1, pageSize = 10): T[] {
    if (!items || !items.length) {
      return [];
    }
    const count = Math.max(1, Math.ceil(items.length / pageSize));
    const current = Math.min(Math.max(1, page || 1), count);
    const start = (current - 1) * pageSize;
    return items.slice(start, start + pageSize);
  }
}
