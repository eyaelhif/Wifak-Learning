import {
  AfterViewInit, Component, ElementRef, EventEmitter, Input, NgZone, OnChanges, OnDestroy, Output,
  QueryList, SimpleChanges, ViewChildren
} from '@angular/core';

import {
  calloutLabel, ReaderBlock, ReaderDocument, ReaderSection, toReaderDocument
} from '../../services/course-document';

/** Section consultée, pour la progression et le suivi d'engagement. */
export interface ReaderPosition {
  index: number;      // position de la section dans l'ordre de lecture
  total: number;      // nombre de sections
  words: number;      // mots de la section (temps de lecture attendu)
}

/**
 * Lecteur de cours numérique : sommaire hiérarchique repliable, lecture
 * continue avec la section courante surlignée, typographie de la charte
 * Wifak (navy pour la structure, rouge pour les actions).
 *
 * Le contenu est affiché TEL QU'EXTRAIT du PDF (texte, listes, tableaux,
 * images, formules, dans l'ordre) : aucune réécriture.
 */
@Component({
  selector: 'app-course-reader',
  templateUrl: './course-reader.component.html',
  styleUrls: ['./course-reader.component.scss']
})
export class CourseReaderComponent implements OnChanges, AfterViewInit, OnDestroy {
  @Input() analysis: any;
  /** Base des URL d'images (service Python). */
  @Input() imageBase = 'http://127.0.0.1:8001/';
  /** Reprise de lecture : position (0 à 1) de la section à afficher à l'ouverture. */
  @Input() startFraction = 0;
  /** Le cours a un quiz : bouton « Passer au quiz » en fin de lecture. */
  @Input() hasQuiz = false;
  @Input() quizLocked = false;
  @Input() readPercent = 0;

  @Output() sectionChange = new EventEmitter<ReaderPosition>();
  @Output() startQuiz = new EventEmitter<void>();

  @ViewChildren('anchor') anchors!: QueryList<ElementRef<HTMLElement>>;

  doc: ReaderDocument | null = null;
  activeId: string | null = null;
  /** Chapitres repliés dans le sommaire. */
  collapsed = new Set<string>();
  /** Sommaire ouvert sur mobile. */
  tocOpen = false;
  zoomed: ReaderBlock | null = null;

  private observer?: IntersectionObserver;
  private visible = new Map<string, number>();
  private sectionIndex = new Map<string, number>();
  private parentOf = new Map<string, string>();
  private wordsBySection = new Map<string, number>();
  private scrolledToStart = false;

  readonly calloutLabel = calloutLabel;

  constructor(private host: ElementRef<HTMLElement>, private zone: NgZone) {}

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['analysis']) {
      this.doc = toReaderDocument(this.analysis);
      this.indexSections();
      // Par défaut : chapitres repliés sauf le premier (sommaire lisible).
      this.collapsed.clear();
      (this.doc?.outline || []).forEach((s, i) => { if (i > 0 && s.children.length) { this.collapsed.add(s.id); } });
      this.activeId = this.doc?.flat[0]?.id || null;
      this.scrolledToStart = false;
      setTimeout(() => this.observe());
    }
    if (changes['startFraction'] && this.startFraction > 0 && !this.scrolledToStart && this.anchors?.length) {
      this.scrolledToStart = true;
      setTimeout(() => this.goToFraction(this.startFraction), 80);
    }
  }

  ngAfterViewInit(): void {
    this.observe();
    this.anchors.changes.subscribe(() => this.observe());
  }

  ngOnDestroy(): void {
    this.observer?.disconnect();
  }

  // ── Données d'affichage ─────────────────────────────────────────────
  get sectionCount(): number { return this.doc?.flat.length || 0; }

  get readingMinutes(): number {
    let words = 0;
    this.wordsBySection.forEach((w) => (words += w));
    return Math.max(1, Math.round(words / 200));
  }

  isChapterStart(b: ReaderBlock, i: number): boolean {
    return b.type === 'heading' && b.level === 1 && i > 0;
  }

  headingTag(b: ReaderBlock): number {
    return Math.min(4, Math.max(2, (b.level || 1) + 1));
  }

  /** Numéro affiché devant un titre, sans répéter celui déjà écrit dans le titre. */
  headingNumber(b: ReaderBlock): string | null {
    const n = b.number;
    if (!n || !b.text) { return null; }
    return b.text.trim().startsWith(n) || /^(chapitre|chapter|partie|part|annexe|section)\b/i.test(b.text.trim())
      ? null : n;
  }

  listIndent(level: number): number { return Math.min(level || 0, 4) * 1.4; }

  tableHasHeader(rows: string[][]): boolean {
    return rows.length > 1 && rows[0].every((c) => c && c.length <= 60);
  }

  imageUrl(path?: string | null): string {
    if (!path) { return ''; }
    if (/^https?:/i.test(path)) { return path; }
    return `${this.imageBase}${path.replace(/^\/+/, '')}`;
  }

  figureWidth(b: ReaderBlock): string {
    // Taille d'origine (part de la largeur de la page), bornée pour rester lisible.
    const w = b.width && b.width > 0 ? Math.min(1, Math.max(0.35, b.width * 1.1)) : 0.8;
    return `${Math.round(w * 100)}%`;
  }

  // ── Sommaire ─────────────────────────────────────────────────────────
  toggle(section: ReaderSection, event?: Event): void {
    event?.stopPropagation();
    if (this.collapsed.has(section.id)) { this.collapsed.delete(section.id); } else { this.collapsed.add(section.id); }
  }

  isOpen(section: ReaderSection): boolean { return !this.collapsed.has(section.id); }

  isActive(section: ReaderSection): boolean { return section.id === this.activeId; }

  /** La section active est dans ce chapitre (pour le surligner replié). */
  containsActive(section: ReaderSection): boolean {
    let id = this.activeId;
    while (id) {
      if (id === section.id) { return true; }
      id = this.parentOf.get(id) || null;
    }
    return false;
  }

  isRead(section: ReaderSection): boolean {
    const idx = this.sectionIndex.get(section.id) ?? 0;
    return this.sectionCount > 0 && ((idx + 1) / this.sectionCount) * 100 <= this.readPercent;
  }

  goTo(section: ReaderSection | string): void {
    const id = typeof section === 'string' ? section : section.id;
    const el = this.host.nativeElement.querySelector<HTMLElement>(`[data-section-anchor="${id}"]`);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      this.setActive(id);
    }
    this.tocOpen = false;
  }

  goToFraction(fraction: number): void {
    const total = this.sectionCount;
    if (total) { this.goToIndex(Math.min(total - 1, Math.round(fraction * (total - 1)))); }
  }

  goToIndex(index: number): void {
    const s = this.doc?.flat[index];
    if (s) { this.goTo(s); }
  }

  // ── Section courante au défilement ───────────────────────────────────
  private indexSections(): void {
    this.sectionIndex.clear();
    this.parentOf.clear();
    this.wordsBySection.clear();
    if (!this.doc) { return; }
    this.doc.flat.forEach((s, i) => this.sectionIndex.set(s.id, i));
    const walk = (nodes: ReaderSection[], parent: string | null) => {
      for (const n of nodes) {
        if (parent) { this.parentOf.set(n.id, parent); }
        walk(n.children || [], n.id);
      }
    };
    walk(this.doc.outline, null);
    for (const b of this.doc.blocks) {
      const key = b.section || '_';
      const text = [b.text, b.caption, ...(b.items || []).map((i) => i.text), ...(b.rows || []).map((r) => r.join(' '))]
        .filter(Boolean).join(' ');
      const words = text.split(/\s+/).filter((w) => /[A-Za-zÀ-ɏ0-9]/.test(w)).length;
      this.wordsBySection.set(key, (this.wordsBySection.get(key) || 0) + words);
    }
  }

  private observe(): void {
    if (!this.anchors || typeof IntersectionObserver === 'undefined') { return; }
    this.observer?.disconnect();
    this.visible.clear();
    this.zone.runOutsideAngular(() => {
      this.observer = new IntersectionObserver((entries) => {
        for (const e of entries) {
          const id = (e.target as HTMLElement).dataset['sectionAnchor'] || '';
          if (e.isIntersecting) { this.visible.set(id, e.boundingClientRect.top); } else { this.visible.delete(id); }
        }
        // Section courante : le titre visible le plus haut ; sinon le dernier
        // titre passé au-dessus de l'écran.
        let best: string | null = null;
        if (this.visible.size) {
          best = [...this.visible.entries()].sort((a, b) => a[1] - b[1])[0][0];
        } else {
          const passed = this.anchors.toArray().map((a) => a.nativeElement)
            .filter((el) => el.getBoundingClientRect().top < 120);
          best = passed.length ? passed[passed.length - 1].dataset['sectionAnchor'] || null : null;
        }
        if (best && best !== this.activeId) { this.zone.run(() => this.setActive(best!)); }
      }, { rootMargin: '-80px 0px -60% 0px', threshold: 0 });
      this.anchors.forEach((a) => this.observer!.observe(a.nativeElement));
    });
    if (!this.scrolledToStart && this.startFraction > 0 && this.anchors.length) {
      this.scrolledToStart = true;
      setTimeout(() => this.goToFraction(this.startFraction), 80);
    }
  }

  private setActive(id: string): void {
    if (id === this.activeId) { return; }
    this.activeId = id;
    // Le chapitre de la section courante s'ouvre dans le sommaire.
    let p = this.parentOf.get(id);
    while (p) { this.collapsed.delete(p); p = this.parentOf.get(p); }
    const index = this.sectionIndex.get(id) ?? 0;
    this.sectionChange.emit({ index, total: this.sectionCount, words: this.wordsBySection.get(id) || 0 });
  }

  trackByIndex(i: number): number { return i; }
}
