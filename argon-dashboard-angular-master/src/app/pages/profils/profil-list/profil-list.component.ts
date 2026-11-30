import { Component, OnInit } from '@angular/core';

import { Profil } from '../../../models/profil.model';
import { Permission } from '../../../models/permission.model';
import { User } from '../../../models/user.model';
import { ProfilService } from '../../../services/profil.service';
import { PermissionService } from '../../../services/permission.service';
import { UserService } from '../../../services/user.service';

/** Permission du catalogue avec sa famille (préfixe de la description : « Cours : … »). */
interface CatalogEntry {
  name: string;
  family: string;
  text: string;
}

@Component({
  selector: 'app-profil-list',
  templateUrl: './profil-list.component.html',
  styleUrls: ['./profil-list.component.scss']
})
export class ProfilListComponent implements OnInit {
  /** Page affichée dans la liste paginée. */
  page = 1;
  readonly pageSize = 9;
  profils: Profil[] = [];
  loading = false;
  message = '';
  error = '';

  // ─── Affichage « Badge épuré » (lecture seule, aucune logique métier) ───
  catalog: CatalogEntry[] = [];
  families: string[] = [];
  users: User[] = [];
  usersLoaded = false;
  private readonly avatarColors = ['#14355E', '#1C4E8B', '#2A62A6', '#7A1E2B', '#0A1A2F'];
  private readonly palette = ['#1C4E8B', '#CE2A3D', '#3B7AC4', '#14355E', '#2A62A6', '#808C8C'];

  constructor(private profilService: ProfilService,
              private permissionService: PermissionService,
              private userService: UserService) {}

  ngOnInit(): void {
    this.loadProfils();
    this.loadContext();
  }

  loadProfils(): void {
    this.loading = true;
    this.error = '';

    this.profilService.getProfils().subscribe({
      next: (profils) => {
        this.profils = profils;
        this.loading = false;
        if (!this.catalog.length) {
          this.buildCatalog([]);
        }
      },
      error: () => {
        this.error = 'Impossible de charger les profils.';
        this.loading = false;
      }
    });
  }

  deleteProfil(profil: Profil): void {
    if (!confirm(`Supprimer le profil « ${profil.name} » ?`)) {
      return;
    }

    this.loading = true;
    this.profilService.deleteProfil(profil.id).subscribe({
      next: () => {
        this.message = 'Profil supprimé.';
        this.loadProfils();
      },
      error: (err) => {
        this.error = err?.error?.message || 'Impossible de supprimer le profil.';
        this.loading = false;
      }
    });
  }

  /** Catalogue des permissions et comptes : uniquement pour l'affichage (les erreurs sont ignorées). */
  private loadContext(): void {
    this.permissionService.getPermissions().subscribe({
      next: (permissions) => this.buildCatalog(permissions || []),
      error: () => this.buildCatalog([])
    });
    this.userService.getUsers().subscribe({
      next: (users) => { this.users = users || []; this.usersLoaded = true; },
      error: () => { this.users = []; this.usersLoaded = false; }
    });
  }

  private buildCatalog(permissions: Permission[]): void {
    let entries: CatalogEntry[] = permissions.map(p => {
      const desc = p.description || '';
      const i = desc.indexOf(' : ');
      return {
        name: p.name,
        family: i > 0 ? desc.slice(0, i) : 'Autres',
        text: i > 0 ? desc.slice(i + 3) : desc
      };
    });
    if (!entries.length) {
      // Sans accès au catalogue : on se contente des permissions présentes dans les profils.
      const names = Array.from(new Set(this.profils.reduce((all: string[], p) => all.concat(p.permissions || []), [])));
      entries = names.map(name => ({ name, family: 'Autres', text: '' }));
    }
    this.catalog = entries;
    this.families = Array.from(new Set(entries.map(e => e.family)));
  }

  // ═════════ Aides d'affichage ═════════

  get totalPermissions(): number {
    return this.catalog.length;
  }

  permissionCount(profil: Profil): number {
    return (profil.permissions || []).length;
  }

  hasPermission(profil: Profil, name: string): boolean {
    return (profil.permissions || []).includes(name);
  }

  hasFamily(profil: Profil, family: string): boolean {
    return this.catalog.some(e => e.family === family && this.hasPermission(profil, e.name));
  }

  familyCount(profil: Profil, family: string): string {
    const all = this.catalog.filter(e => e.family === family);
    const own = all.filter(e => this.hasPermission(profil, e.name)).length;
    return `${family} : ${own}/${all.length}`;
  }

  accessLabel(profil: Profil): string {
    const n = this.permissionCount(profil);
    if (!n) { return 'Espace apprenant'; }
    return this.totalPermissions && n >= this.totalPermissions ? 'Accès complet' : 'Accès partiel';
  }

  /** Couleur d'accent : déduite du nom du profil, sinon d'une palette. */
  colorOf(profil: Profil, index: number): string {
    const n = (profil.name || '').toUpperCase();
    if (n.includes('ADMIN')) { return '#14355E'; }
    if (n.includes('VALID')) { return '#3B7AC4'; }
    if (n.includes('FORMAT')) { return '#CE2A3D'; }
    if (n.includes('APPREN')) { return '#1C4E8B'; }
    return this.palette[index % this.palette.length];
  }

  membersOf(profil: Profil): User[] {
    return this.users.filter(u => (u.profils || []).includes(profil.name));
  }

  get coveredUsers(): number {
    return this.users.filter(u => (u.profils || []).length > 0).length;
  }

  get profilsWithoutMembers(): number {
    return this.profils.filter(p => this.membersOf(p).length === 0).length;
  }

  initials(name: string): string {
    return (name || '?').split(' ').filter(Boolean).map(w => w[0]).slice(0, 2).join('').toUpperCase();
  }

  avatarBg(user: User): string {
    return `linear-gradient(135deg, ${this.avatarColors[Math.abs(user.id || 0) % this.avatarColors.length]}, #0A1A2F)`;
  }

  trackById(_: number, profil: Profil): number {
    return profil.id;
  }
}
