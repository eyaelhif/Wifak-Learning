/**
 * Document hiérarchique d'un cours PDF, tel qu'affiché par le lecteur
 * (`CourseReaderComponent`).
 *
 * Source principale : le champ `document` de l'analyse (service Python,
 * Docling + PyMuPDF). Pour les analyses plus anciennes qui ne l'ont pas, le
 * document est reconstitué ici à partir de `structured_content` (titres de
 * chapitre / sous-chapitre, paragraphes, listes, images) : rien n'est
 * réécrit, seul l'agencement change.
 */

export type ReaderBlockType =
  | 'title' | 'heading' | 'paragraph' | 'list' | 'table' | 'figure'
  | 'formula' | 'code' | 'callout' | 'footnote';

export interface ReaderListItem {
  text: string;
  level: number;
  marker?: string;
}

export interface ReaderBlock {
  type: ReaderBlockType;
  id?: string;
  section?: string | null;
  page?: number;
  text?: string;
  level?: number;
  number?: string | null;
  bold?: boolean;
  ordered?: boolean;
  items?: ReaderListItem[];
  rows?: string[][];
  image?: string | null;
  caption?: string;
  width?: number | null;
  role?: string;
  label?: string;
}

export interface ReaderSection {
  id: string;
  level: number;
  title: string;
  number?: string | null;
  page?: number;
  kind?: string | null;
  children: ReaderSection[];
}

export interface ReaderDocument {
  title: string;
  engine: string;
  outline: ReaderSection[];
  blocks: ReaderBlock[];
  pages: number;
  /** Sections dans l'ordre de lecture (toutes profondeurs). */
  flat: ReaderSection[];
}

interface LegacyBlock {
  type: string;
  title?: string | null;
  content?: string;
  page?: number;
  images?: string[];
  indent_level?: number;
  marker?: string | null;
  is_bold?: boolean;
}

const CALLOUT_LABEL: Record<string, string> = {
  definition: 'Définition', example: 'Exemple', remark: 'Remarque',
  warning: 'Attention', important: 'À retenir'
};

export function calloutLabel(role?: string, label?: string): string {
  return label || CALLOUT_LABEL[role || ''] || 'Remarque';
}

/** Document du lecteur pour une analyse (nouveau champ, ou reconstitution). */
export function toReaderDocument(analysis: any): ReaderDocument | null {
  if (!analysis) { return null; }
  const doc = analysis.document;
  if (doc && Array.isArray(doc.blocks) && doc.blocks.length) {
    const outline: ReaderSection[] = doc.outline || [];
    return {
      title: doc.title || analysis.title || '',
      engine: doc.engine || 'pipeline',
      outline,
      blocks: doc.blocks as ReaderBlock[],
      pages: (doc.pages || []).length || analysis.metadata?.pages || 0,
      flat: flatten(outline)
    };
  }
  const legacy: LegacyBlock[] = analysis.structured_content || [];
  if (!legacy.length) { return null; }
  return fromLegacy(analysis, legacy);
}

function flatten(nodes: ReaderSection[], out: ReaderSection[] = []): ReaderSection[] {
  for (const n of nodes) {
    out.push(n);
    flatten(n.children || [], out);
  }
  return out;
}

const NUMBER_RE = /^(\d{1,2}(?:\.\d{1,2}){0,3})[.)\s-]\s*\S/;

function fromLegacy(analysis: any, legacy: LegacyBlock[]): ReaderDocument {
  const blocks: ReaderBlock[] = [];
  const outline: ReaderSection[] = [];
  const stack: ReaderSection[] = [];
  let section: string | null = null;
  let count = 0;
  let lastTitle = '';
  let list: ReaderBlock | null = null;
  const close = () => { if (list) { blocks.push(list); list = null; } };
  const push = (b: ReaderBlock) => { close(); b.section = section; blocks.push(b); };

  const title = analysis.title || '';
  if (title) { blocks.push({ type: 'title', text: title, section: null, page: 1 }); }

  for (const b of legacy) {
    const text = (b.content || '').trim();
    if (b.type === 'chapter_title' || b.type === 'subchapter_title') {
      const heading = (b.title || text).trim();
      if (!heading || heading.toLowerCase() === lastTitle) { continue; }
      if (heading.toLowerCase() === title.trim().toLowerCase() && !count) { continue; }
      lastTitle = heading.toLowerCase();
      const level = b.type === 'chapter_title' ? 1 : 2;
      count += 1;
      const m = NUMBER_RE.exec(heading);
      const node: ReaderSection = {
        id: `s${count}`, level, title: heading, number: m ? m[1] : null, page: b.page, children: []
      };
      while (stack.length && stack[stack.length - 1].level >= level) { stack.pop(); }
      (stack.length ? stack[stack.length - 1].children : outline).push(node);
      stack.push(node);
      section = node.id;
      push({ type: 'heading', id: node.id, level, text: heading, number: node.number, page: b.page });
      continue;
    }
    if (b.type === 'list') {
      if (!list) { list = { type: 'list', ordered: false, items: [], section, page: b.page }; }
      list.items!.push({ text, level: b.indent_level || 0, marker: b.marker || '' });
      continue;
    }
    const image = (b.images || [])[0] || null;
    if (b.type === 'image' && image) { push({ type: 'figure', image, page: b.page }); continue; }
    if (b.type === 'formula' && image) { push({ type: 'formula', image, page: b.page }); continue; }
    if (b.type === 'table') {
      push(image ? { type: 'table', image, rows: [], page: b.page } : { type: 'paragraph', text, page: b.page });
      continue;
    }
    if (b.type === 'box' && image) { push({ type: 'figure', image, page: b.page }); continue; }
    // « Définition » devinée à partir d'un mot de la ligne : pas d'encadré, la ligne reste un
    // paragraphe (les vrais encadrés « Définition : … » du document gardent leur cadre).
    if (b.type === 'example' && text) {
      push({ type: 'callout', role: b.type, text, page: b.page });
      continue;
    }
    if (text && text !== '[Formule]' && text !== '[Tableau]') {
      push({ type: 'paragraph', text, bold: !!b.is_bold, page: b.page });
    }
  }
  close();
  return {
    title, engine: 'structured_content', outline, blocks,
    pages: analysis.metadata?.pages || 0, flat: flatten(outline)
  };
}
