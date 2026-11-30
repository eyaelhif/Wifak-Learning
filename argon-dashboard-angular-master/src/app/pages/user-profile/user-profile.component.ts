import { Component, OnInit } from '@angular/core';

import { MyProfile, UserService } from '../../services/user.service';
import { AuthService } from '../../services/auth.service';
import { PointsService, PointsSummary } from '../../services/points.service';

/**
 * Page « Mon profil » du backoffice : carte d'identité avec photo, cours
 * créés / suivis en frise, et activité.
 */
@Component({
  selector: 'app-user-profile',
  templateUrl: './user-profile.component.html',
  styleUrls: ['./user-profile.component.scss']
})
export class UserProfileComponent implements OnInit {
  profile?: MyProfile;
  loading = false;
  error = '';
  success = '';

  editingName = false;
  nameDraft = '';
  savingName = false;

  uploadingAvatar = false;
  avatarError = '';

  coursesTab: 'created' | 'followed' = 'created';
  /** Pagination des cours (7 par page), une page par onglet. */
  readonly coursesPageSize = 7;
  createdPage = 1;
  followedPage = 1;
  points: PointsSummary | null = null;

  constructor(private userService: UserService, private authService: AuthService, private pointsService: PointsService) {}

  ngOnInit(): void {
    this.load();
    this.pointsService.getMine().subscribe({ next: (p) => (this.points = p), error: () => undefined });
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.userService.getMyProfile().subscribe({
      next: (profile) => {
        this.applyProfile(profile);
        this.coursesTab = profile.createdCourses.length || !profile.followedCourses.length ? 'created' : 'followed';
        this.loading = false;
      },
      error: (err) => {
        this.error = err?.error?.message || 'Impossible de charger votre profil.';
        this.loading = false;
      }
    });
  }

  get avatarUrl(): string | null {
    if (!this.profile?.hasAvatar) {
      return null;
    }
    return this.userService.avatarUrl(this.profile.id, this.profile.avatarUpdatedAt);
  }

  get initials(): string {
    const name = (this.profile?.fullName || '?').trim();
    return name.split(/\s+/).slice(0, 2).map((part) => part.charAt(0)).join('').toUpperCase();
  }

  // ── Photo de profil ──────────────────────────────────────────────────
  onAvatarSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) {
      return;
    }
    if (!['image/png', 'image/jpeg', 'image/webp', 'image/gif'].includes(file.type)) {
      this.avatarError = 'Formats acceptés : PNG, JPEG, WEBP ou GIF.';
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      this.avatarError = 'L\'image ne doit pas dépasser 2 Mo.';
      return;
    }
    this.avatarError = '';
    this.uploadingAvatar = true;
    this.userService.uploadMyAvatar(file).subscribe({
      next: (profile) => {
        this.applyProfile(profile);
        this.uploadingAvatar = false;
        this.success = 'Photo de profil mise à jour.';
      },
      error: (err) => {
        this.avatarError = err?.error?.message || 'Impossible d\'envoyer la photo.';
        this.uploadingAvatar = false;
      }
    });
  }

  removeAvatar(): void {
    if (!confirm('Retirer votre photo de profil ?')) {
      return;
    }
    this.uploadingAvatar = true;
    this.userService.deleteMyAvatar().subscribe({
      next: (profile) => {
        this.applyProfile(profile);
        this.uploadingAvatar = false;
      },
      error: (err) => {
        this.avatarError = err?.error?.message || 'Impossible de retirer la photo.';
        this.uploadingAvatar = false;
      }
    });
  }

  // ── Nom ──────────────────────────────────────────────────────────────
  startEditName(): void {
    this.nameDraft = this.profile?.fullName || '';
    this.editingName = true;
    this.success = '';
  }

  saveName(): void {
    const name = this.nameDraft.trim();
    if (name.length < 3) {
      this.error = 'Le nom doit contenir au moins 3 caractères.';
      return;
    }
    this.savingName = true;
    this.error = '';
    this.userService.updateMyProfile(name).subscribe({
      next: (profile) => {
        this.applyProfile(profile);
        this.editingName = false;
        this.savingName = false;
        this.success = 'Profil mis à jour.';
      },
      error: (err) => {
        this.error = err?.error?.message || 'Impossible de modifier le nom.';
        this.savingName = false;
      }
    });
  }

  // ── Affichage ────────────────────────────────────────────────────────
  formatDate(value?: string | null, withTime = false): string {
    if (!value) {
      return '—';
    }
    return new Date(value).toLocaleDateString('fr-FR', withTime
      ? { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' }
      : { day: 'numeric', month: 'long', year: 'numeric' });
  }

  /** Teinte de la carte n°i de la frise (comme la maquette : couleurs alternées). */
  tint(index: number): string {
    return ['tint-navy', 'tint-gold', 'tint-crimson'][index % 3];
  }

  /** Répercute le profil dans la session (nom et photo de la barre latérale). */
  private applyProfile(profile: MyProfile): void {
    this.profile = profile;
    const current = this.authService.getCurrentUser();
    if (current) {
      this.authService.updateCurrentUser({
        ...current,
        fullName: profile.fullName,
        avatarVersion: profile.hasAvatar ? (profile.avatarUpdatedAt || 'x') : undefined
      });
    }
  }
}
