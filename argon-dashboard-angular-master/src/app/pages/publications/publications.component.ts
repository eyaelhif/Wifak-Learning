import { Component, OnInit } from '@angular/core';

import { CourseService, PublicationSubmission } from '../../services/course.service';
import { AuthService } from '../../services/auth.service';

type Tab = 'PENDING_REVIEW' | 'PUBLISHED' | 'CHANGES_REQUESTED' | 'REJECTED' | 'ALL';

/**
 * Page « Validations » : les cours dont la publication a été demandée.
 * L'administrateur valide (publication dans le frontoffice), demande des
 * modifications ou refuse, avec une remarque transmise au formateur
 * (notification dans le backoffice + e-mail).
 */
@Component({
  selector: 'app-publications',
  templateUrl: './publications.component.html',
  styleUrls: ['./publications.component.scss']
})
export class PublicationsComponent implements OnInit {
  /** Page affichée dans la liste paginée. */
  page = 1;
  submissions: PublicationSubmission[] = [];
  tab: Tab = 'PENDING_REVIEW';
  loading = false;
  error = '';
  success = '';
  comments: { [courseId: number]: string } = {};
  busyId: number | null = null;

  readonly tabs: { key: Tab; label: string }[] = [
    { key: 'PENDING_REVIEW', label: 'À valider' },
    { key: 'CHANGES_REQUESTED', label: 'Modifications demandées' },
    { key: 'PUBLISHED', label: 'Publiés' },
    { key: 'REJECTED', label: 'Refusés' },
    { key: 'ALL', label: 'Tout' }
  ];

  constructor(private courseService: CourseService, private authService: AuthService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.courseService.getSubmissions('ALL').subscribe({
      next: (items) => {
        this.submissions = items;
        this.loading = false;
      },
      error: (err) => {
        this.error = err?.error?.message || 'Impossible de charger les demandes de publication.';
        this.loading = false;
      }
    });
  }

  get visible(): PublicationSubmission[] {
    return this.tab === 'ALL' ? this.submissions : this.submissions.filter((s) => s.status === this.tab);
  }

  count(tab: Tab): number {
    return tab === 'ALL' ? this.submissions.length : this.submissions.filter((s) => s.status === tab).length;
  }

  decide(s: PublicationSubmission, decision: 'APPROVE' | 'CHANGES' | 'REJECT'): void {
    const comment = (this.comments[s.courseId] || '').trim();
    if (decision !== 'APPROVE' && !comment) {
      this.error = decision === 'CHANGES'
        ? 'Indiquez les modifications attendues dans la remarque.'
        : 'Indiquez la raison du refus dans la remarque.';
      return;
    }
    const labels = { APPROVE: 'valider et publier', CHANGES: 'demander des modifications pour', REJECT: 'refuser' };
    if (!confirm(`Voulez-vous ${labels[decision]} « ${s.title} » ?`)) {
      return;
    }
    this.busyId = s.courseId;
    this.error = '';
    this.success = '';
    this.courseService.reviewPublication(s.courseId, decision, comment).subscribe({
      next: () => {
        this.busyId = null;
        this.comments[s.courseId] = '';
        this.success = decision === 'APPROVE'
          ? `« ${s.title} » est publié. Le formateur a été notifié.`
          : `Votre réponse a été envoyée au formateur de « ${s.title} ».`;
        this.load();
      },
      error: (err) => {
        this.busyId = null;
        this.error = err?.error?.message || 'Impossible d\'enregistrer la décision.';
      }
    });
  }

  /** Ouvre le cours dans le frontoffice (aperçu, avec la session courante). */
  previewUrl(s: PublicationSubmission): string {
    return this.authService.buildFrontofficeSessionUrl(`http://localhost:4200/frontoffice/courses/${s.courseId}/ai`);
  }

  statusLabel(status: string): string {
    switch (status) {
      case 'PENDING_REVIEW': return 'En attente de validation';
      case 'PUBLISHED': return 'Publié';
      case 'CHANGES_REQUESTED': return 'Modifications demandées';
      case 'REJECTED': return 'Refusé';
      default: return 'Brouillon';
    }
  }

  formatDate(value?: string | null): string {
    if (!value) { return '—'; }
    return new Date(value).toLocaleString('fr-FR', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  }
}
