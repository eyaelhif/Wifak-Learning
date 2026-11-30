import { Component, ElementRef, HostListener, OnInit, ViewChild } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';

import { CourseService } from '../../../services/course.service';

/** Bloc du contenu structuré produit par l'analyse (structured_content). */
interface ContentBlock {
  type: string;
  content: string;
  images?: string[];
  bold_ranges?: unknown;
  page?: number | null;
  [key: string]: unknown;
}

/** Diapositive telle que l'apprenant la verra : un titre puis ses blocs. */
interface EditableSlide {
  title: ContentBlock | null;
  blocks: ContentBlock[];
}

/**
 * Relecture et correction des diapositives générées par l'analyse IA.
 *
 * À gauche : les diapositives, reconstruites comme dans le frontoffice (chaque
 * titre de chapitre ou de sous-chapitre ouvre une diapositive), regroupées par
 * chapitre repliable. À droite : la page du PDF d'origine d'où vient la
 * diapositive sélectionnée, rendue en image par le service IA
 * (GET /api/v1/courses/{id}/source/pages/{n}).
 * À l'enregistrement, le contenu structuré est renvoyé à Spring
 * (PUT /api/course-ai/course/{id}/structured-content) et le cours repasse
 * en brouillon pour être revalidé.
 */
@Component({
  selector: 'app-slides-editor',
  templateUrl: './slides-editor.component.html',
  styleUrls: ['./slides-editor.component.scss']
})
export class SlidesEditorComponent implements OnInit {
  readonly imageBase = 'http://127.0.0.1:8001/';
  readonly textTypes = ['paragraph', 'list', 'definition', 'example', 'box'];
  readonly typeLabels: { [type: string]: string } = {
    paragraph: 'Paragraphe', list: 'Point de liste', definition: 'Définition', example: 'Exemple',
    box: 'Encadré', image: 'Image', formula: 'Formule', table: 'Tableau'
  };
  private readonly helpKey = 'wifak.slidesEditor.helpHidden';

  courseId!: number;
  courseTitle = '';
  slides: EditableSlide[] = [];
  loading = true;
  saving = false;
  dirty = false;
  error = '';
  success = '';
  showHelp = true;

  /** Support d'origine (pages du PDF rendues en image). */
  sourceBase = '';
  pdfFile = '';
  pdfAvailable = false;
  sourceHint = '';
  pageCount = 0;
  currentPage = 1;
  pages: number[] = [];
  /** Page agrandie en plein écran (0 = aucune). */
  enlarged = 0;
  /** Page d'où vient la diapositive sélectionnée (encadrée en bleu dans le PDF). */
  targetPage = 0;
  @ViewChild('pdfScroll') pdfScroll?: ElementRef<HTMLElement>;
  activeSlide = -1;

  /** Chapitres repliés (par objet, pour rester justes quand on déplace ou supprime une diapositive). */
  collapsed = new Set<EditableSlide>();

  constructor(private route: ActivatedRoute, private router: Router, private courseService: CourseService) {}

  ngOnInit(): void {
    this.courseId = Number(this.route.snapshot.paramMap.get('id'));
    try { this.showHelp = localStorage.getItem(this.helpKey) !== '1'; } catch { this.showHelp = true; }
    this.load();
  }

  private load(): void {
    this.loading = true;
    this.error = '';
    this.courseService.getCourseAnalysis(this.courseId).subscribe({
      next: record => {
        this.courseTitle = record.title || '';
        const blocks = ((record.analysis as any)?.structured_content || []) as ContentBlock[];
        this.slides = this.toSlides(blocks);
        this.collapseAll();
        this.dirty = false;
        this.loading = false;
        this.initSource(record.pythonCourseId || (record.analysis as any)?.course_id);
      },
      error: () => {
        this.error = "Ce cours n'a pas encore d'analyse : importez un PDF depuis le Studio.";
        this.loading = false;
      }
    });
  }

  hideHelp(): void {
    this.showHelp = false;
    try { localStorage.setItem(this.helpKey, '1'); } catch { /* stockage indisponible : l'aide réapparaîtra */ }
  }

  // ── Support d'origine ────────────────────────────────────────────
  private initSource(pythonCourseId: string | undefined): void {
    if (!pythonCourseId || this.sourceBase) { return; }
    this.sourceBase = `${this.imageBase}api/v1/courses/${pythonCourseId}/source/pages`;
    this.pdfFile = `${this.imageBase}storage/uploads/${pythonCourseId}/original.pdf`;
    fetch(this.sourceBase)
      .then(res => res.ok ? res.json() : Promise.reject())
      .then((data: { pages: number }) => {
        this.pageCount = data.pages;
        this.pages = Array.from({ length: data.pages }, (_, i) => i + 1);
        this.pdfAvailable = data.pages > 0;
      })
      .catch(() => {
        this.pdfAvailable = false;
        // Le PDF existe mais la route des pages ne répond pas : le service IA n'a pas été relancé.
        fetch(this.pdfFile, { method: 'HEAD' })
          .then(res => this.sourceHint = res.ok
            ? 'Le PDF existe, mais le service IA doit être relancé pour afficher ses pages.'
            : "Aucun PDF d'origine n'a été trouvé pour ce cours.")
          .catch(() => this.sourceHint = 'Le service IA (port 8001) ne répond pas.');
      });
  }

  pageImage(page: number): string {
    return `${this.sourceBase}/${page}`;
  }

  /** Fait défiler le PDF (verticalement) jusqu'à la page demandée. */
  showPage(page: number, smooth = true): void {
    if (!this.pdfAvailable) { return; }
    const target = Math.min(Math.max(1, page), this.pageCount);
    const box = this.pdfScroll?.nativeElement;
    const el = box?.querySelector<HTMLElement>(`[data-page="${target}"]`);
    if (!box || !el) { return; }
    box.scrollTo({ top: el.offsetTop - 12, behavior: smooth ? 'smooth' : 'auto' });
  }

  prevPage(): void { this.showPage(this.currentPage - 1); }
  nextPage(): void { this.showPage(this.currentPage + 1); }

  /** Met à jour le numéro de page affiché pendant que le formateur fait défiler le PDF. */
  onPdfScroll(): void {
    const box = this.pdfScroll?.nativeElement;
    if (!box) { return; }
    const middle = box.scrollTop + box.clientHeight / 3;
    let page = 1;
    box.querySelectorAll<HTMLElement>('[data-page]').forEach(el => {
      if (el.offsetTop <= middle) { page = Number(el.dataset.page); }
    });
    this.currentPage = page;
  }

  /** Page précédente / suivante au clavier (hors saisie). Échap : ferme la page agrandie. */
  @HostListener('document:keydown', ['$event'])
  onKey(event: KeyboardEvent): void {
    if (event.key === 'Escape') { this.enlarged = 0; return; }
    const tag = (event.target as HTMLElement)?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA') { return; }
    if (event.key === 'PageUp') { event.preventDefault(); this.prevPage(); }
    if (event.key === 'PageDown') { event.preventDefault(); this.nextPage(); }
  }

  /** Page du PDF d'où vient la diapositive (celle de son titre, sinon de son premier bloc). */
  slidePage(slide: EditableSlide): number | null {
    const page = slide.title?.page ?? slide.blocks.find(b => b.page)?.page;
    return typeof page === 'number' && page > 0 ? page : null;
  }

  /** Sélectionne une diapositive et affiche à droite la page d'où elle vient. */
  focusSlide(index: number): void {
    const slide = this.slides[index];
    if (!slide) { return; }
    this.activeSlide = index;
    const page = this.slidePage(slide);
    this.targetPage = page || 0;
    if (page) { this.showPage(page); }
  }

  /** La page affichée correspond-elle à la diapositive sélectionnée ? */
  get inSync(): boolean {
    const slide = this.slides[this.activeSlide];
    return !!slide && !!this.targetPage && Math.abs(this.targetPage - this.currentPage) <= 1;
  }

  // ── Chapitres repliables : un chapitre regroupe ses sous-chapitres jusqu'au chapitre suivant ──
  isChapter(slide: EditableSlide): boolean {
    return slide.title?.type === 'chapter_title';
  }

  private chapterOf(index: number): EditableSlide | null {
    for (let i = index; i >= 0; i--) {
      if (this.isChapter(this.slides[i])) { return this.slides[i]; }
    }
    return null;
  }

  /** Diapositive cachée parce que son chapitre est replié (le titre du chapitre reste visible). */
  isHidden(index: number): boolean {
    const chapter = this.chapterOf(index);
    return !!chapter && chapter !== this.slides[index] && this.collapsed.has(chapter);
  }

  isCollapsed(slide: EditableSlide): boolean {
    return this.collapsed.has(slide);
  }

  /** Nombre de sous-chapitres rangés sous ce chapitre. */
  childCount(index: number): number {
    let count = 0;
    for (let i = index + 1; i < this.slides.length && !this.isChapter(this.slides[i]); i++) { count++; }
    return count;
  }

  toggleChapter(slide: EditableSlide, event: Event): void {
    event.stopPropagation();
    if (this.collapsed.has(slide)) { this.collapsed.delete(slide); } else { this.collapsed.add(slide); }
  }

  collapseAll(): void {
    this.collapsed = new Set(this.slides.filter(s => this.isChapter(s)));
  }

  expandAll(): void {
    this.collapsed = new Set<EditableSlide>();
  }

  get chapterCount(): number {
    return this.slides.filter(s => this.isChapter(s)).length;
  }

  // ── Construction des diapositives ────────────────────────────────
  private isTitle(block: ContentBlock): boolean {
    return block.type === 'chapter_title' || block.type === 'subchapter_title';
  }

  private toSlides(blocks: ContentBlock[]): EditableSlide[] {
    const slides: EditableSlide[] = [];
    let current: EditableSlide | null = null;
    for (const block of blocks) {
      if (this.isTitle(block)) {
        current = { title: block, blocks: [] };
        slides.push(current);
      } else {
        if (!current) {
          current = { title: null, blocks: [] };
          slides.push(current);
        }
        current.blocks.push(block);
      }
    }
    return slides;
  }

  private toBlocks(): ContentBlock[] {
    const out: ContentBlock[] = [];
    for (const slide of this.slides) {
      if (slide.title) { out.push(slide.title); }
      out.push(...slide.blocks);
    }
    return out;
  }

  isText(block: ContentBlock): boolean {
    return this.textTypes.includes(block.type);
  }

  label(block: ContentBlock): string {
    return this.typeLabels[block.type] || block.type;
  }

  /** Hauteur du champ selon la longueur du texte (pas de barre de défilement pour un paragraphe moyen). */
  rowsFor(block: ContentBlock): number {
    return Math.min(10, Math.max(2, Math.ceil((block.content || '').length / 70) + 1));
  }

  imageOf(block: ContentBlock): string | null {
    const path = block.images && block.images.length ? block.images[0] : null;
    return path ? this.imageBase + path : null;
  }

  // ── Modifications ────────────────────────────────────────────────
  /** Texte modifié : les positions de gras calculées sur l'ancien texte ne sont plus valables. */
  changed(block: ContentBlock): void {
    delete block.bold_ranges;
    this.markDirty();
  }

  private markDirty(): void {
    this.dirty = true;
    this.success = '';
  }

  moveBlock(slide: EditableSlide, index: number, delta: number, event?: Event): void {
    event?.stopPropagation();
    const target = index + delta;
    if (target < 0 || target >= slide.blocks.length) { return; }
    [slide.blocks[index], slide.blocks[target]] = [slide.blocks[target], slide.blocks[index]];
    this.markDirty();
  }

  removeBlock(slide: EditableSlide, index: number, event?: Event): void {
    event?.stopPropagation();
    slide.blocks.splice(index, 1);
    this.markDirty();
  }

  addParagraph(slide: EditableSlide, index: number, event?: Event): void {
    event?.stopPropagation();
    const page = slide.blocks[index]?.page ?? slide.title?.page ?? null;
    slide.blocks.splice(index + 1, 0, { type: 'paragraph', content: '', images: [], page });
    this.markDirty();
  }

  moveSlide(index: number, delta: number, event?: Event): void {
    event?.stopPropagation();
    const target = index + delta;
    if (target < 0 || target >= this.slides.length) { return; }
    [this.slides[index], this.slides[target]] = [this.slides[target], this.slides[index]];
    this.activeSlide = target;
    this.markDirty();
  }

  removeSlide(index: number, event?: Event): void {
    event?.stopPropagation();
    if (!confirm('Supprimer cette diapositive et tout son contenu ?')) { return; }
    this.slides.splice(index, 1);
    this.activeSlide = -1;
    this.markDirty();
  }

  /** Annule les modifications non enregistrées en rechargeant l'analyse. */
  discard(): void {
    if (!confirm('Annuler toutes les modifications non enregistrées ?')) { return; }
    this.activeSlide = -1;
    this.load();
  }

  save(): void {
    if (this.saving) { return; }
    const emptyTitle = this.slides.find(s => s.title && !s.title.content.trim());
    if (emptyTitle) { this.error = 'Une diapositive a un titre vide.'; return; }
    // Les paragraphes laissés vides sont simplement retirés.
    this.slides.forEach(s => s.blocks = s.blocks.filter(b => !this.isText(b) || b.content.trim()));
    this.error = '';
    this.saving = true;
    this.courseService.updateStructuredContent(this.courseId, this.toBlocks()).subscribe({
      next: () => {
        this.saving = false;
        this.dirty = false;
        this.success = 'Diapositives enregistrées. Le cours repasse en brouillon et doit être revalidé.';
      },
      error: err => {
        this.saving = false;
        this.error = err?.error?.message || "Les diapositives n'ont pas pu être enregistrées.";
      }
    });
  }

  back(): void {
    if (this.dirty && !confirm('Des modifications ne sont pas enregistrées. Quitter quand même ?')) { return; }
    this.router.navigate(['/admin/courses', this.courseId, 'studio']);
  }
}
