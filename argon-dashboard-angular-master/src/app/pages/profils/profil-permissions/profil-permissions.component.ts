import { Component, OnInit } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { finalize } from 'rxjs';

import { Permission } from '../../../models/permission.model';
import { Profil } from '../../../models/profil.model';
import { PermissionService } from '../../../services/permission.service';
import { ProfilService } from '../../../services/profil.service';

/** Regroupement des permissions (catalogue fixe) par domaine fonctionnel. */
const PERMISSION_GROUPS: { title: string; names: string[] }[] = [
  { title: 'Utilisateurs & accès', names: ['MANAGE_USERS', 'MANAGE_PROFILS'] },
  { title: 'Cours', names: ['VIEW_COURSES', 'CREATE_COURSE', 'EDIT_COURSE', 'DELETE_COURSE'] },
  { title: 'Contenu IA', names: ['GENERATE_AI_CONTENT', 'VALIDATE_CONTENT'] },
  { title: 'Quiz', names: ['CREATE_QUIZ', 'EDIT_QUIZ', 'DELETE_QUIZ'] },
  { title: 'Suivi & statistiques', names: ['VIEW_STATISTICS'] }
];

@Component({
  selector: 'app-profil-permissions',
  templateUrl: './profil-permissions.component.html',
  styleUrls: ['./profil-permissions.component.scss']
})
export class ProfilPermissionsComponent implements OnInit {
  profil: Profil | null = null;
  permissions: Permission[] = [];
  selectedPermissionIds = new Set<number>();
  loading = false;
  saving = false;
  error = '';

  constructor(
    private route: ActivatedRoute,
    private router: Router,
    private profilService: ProfilService,
    private permissionService: PermissionService
  ) {}

  ngOnInit(): void {
    const id = Number(this.route.snapshot.paramMap.get('id'));
    this.loadData(id);
  }

  /** Permissions regroupées par domaine (les inconnues vont dans « Autres »). */
  get groups(): { title: string; permissions: Permission[] }[] {
    const known = new Set(PERMISSION_GROUPS.flatMap((g) => g.names));
    const groups = PERMISSION_GROUPS.map((g) => ({
      title: g.title,
      permissions: g.names
        .map((name) => this.permissions.find((p) => p.name === name))
        .filter((p): p is Permission => !!p)
    }));
    const others = this.permissions.filter((p) => !known.has(p.name));
    if (others.length) {
      groups.push({ title: 'Autres', permissions: others });
    }
    return groups.filter((g) => g.permissions.length > 0);
  }

  /** Coche ou décoche toutes les permissions d'un domaine. */
  toggleGroup(permissions: Permission[], checked: boolean): void {
    permissions.forEach((p) => this.togglePermission(p.id, checked));
  }

  isGroupSelected(permissions: Permission[]): boolean {
    return permissions.every((p) => this.selectedPermissionIds.has(p.id));
  }

  togglePermission(permissionId: number, checked: boolean): void {
    if (checked) {
      this.selectedPermissionIds.add(permissionId);
      return;
    }

    this.selectedPermissionIds.delete(permissionId);
  }

  isSelected(permissionId: number): boolean {
    return this.selectedPermissionIds.has(permissionId);
  }

  save(): void {
    if (!this.profil) {
      return;
    }

    this.saving = true;
    this.error = '';
    this.profilService
      .updateProfilPermissions(this.profil.id, Array.from(this.selectedPermissionIds))
      .pipe(finalize(() => (this.saving = false)))
      .subscribe({
        next: () => this.router.navigate(['/admin/profils']),
        error: (err) => (this.error = err?.error?.message || 'Impossible d\'enregistrer les permissions du profil.')
      });
  }

  private loadData(profilId: number): void {
    this.loading = true;
    this.error = '';

    this.profilService.getProfil(profilId).subscribe({
      next: (profil) => {
        this.profil = profil;
        this.permissionService.getPermissions().pipe(finalize(() => (this.loading = false))).subscribe({
          next: (permissions) => {
            this.permissions = permissions;
            this.selectedPermissionIds = new Set(
              permissions
                .filter((permission) => profil.permissions?.includes(permission.name))
                .map((permission) => permission.id)
            );
          },
          error: () => (this.error = 'Impossible de charger les permissions.')
        });
      },
      error: () => {
        this.error = 'Impossible de charger le profil.';
        this.loading = false;
      }
    });
  }
}
