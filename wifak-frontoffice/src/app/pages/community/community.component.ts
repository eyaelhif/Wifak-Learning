import { Component, OnInit } from '@angular/core';

import {
  CommunityPost, CommunityService, LearnerRank, Leaderboard, TeacherRank
} from '../../services/community.service';
import { PointsService } from '../../services/points.service';
import { COMMUNITY_PHOTO } from '../../services/course-photo';

/**
 * Communauté : classement des apprenants (points), meilleurs formateurs et
 * espace de discussion (sujets, réponses aux messages des autres, « j'aime »).
 */
@Component({
  selector: 'app-community',
  templateUrl: './community.component.html',
  styleUrls: ['./community.component.scss']
})
export class CommunityComponent implements OnInit {
  leaderboard: Leaderboard | null = null;
  posts: CommunityPost[] = [];
  tags: string[] = ['Général', 'Conformité', 'Risques', 'Crédit', 'Service client', 'Digital', 'Management', 'Entraide'];
  activeTag: string | null = null;
  /** Page affichée dans la liste paginée des discussions. */
  postPage = 1;

  loadingBoard = true;
  loadingPosts = true;
  error = '';

  // Nouveau sujet
  composerOpen = false;
  newTitle = '';
  newTag = 'Général';
  newContent = '';
  publishing = false;
  publishError = '';

  // Réponses
  replyingTo: number | null = null;
  replyDraft = '';
  sendingReply = false;
  expanded: { [postId: number]: boolean } = {};

  readonly bannerImage = `linear-gradient(100deg, rgba(15, 28, 63, 0.92) 0%, rgba(31, 67, 106, 0.7) 50%, rgba(15, 28, 63, 0.15) 100%), url('${COMMUNITY_PHOTO}')`;

  constructor(private communityService: CommunityService, private pointsService: PointsService) {}

  ngOnInit(): void {
    this.loadLeaderboard();
    this.loadPosts();
  }

  // ── Chargement ──
  loadLeaderboard(): void {
    this.loadingBoard = true;
    this.communityService.getLeaderboard().subscribe({
      next: (board) => {
        this.leaderboard = board;
        if (board.tags?.length) {
          this.tags = board.tags;
        }
        this.loadingBoard = false;
      },
      error: () => {
        this.loadingBoard = false;
        this.error = 'Impossible de charger le classement.';
      }
    });
  }

  loadPosts(): void {
    this.loadingPosts = true;
    this.communityService.getPosts(this.activeTag).subscribe({
      next: (posts) => {
        this.posts = posts;
        this.loadingPosts = false;
      },
      error: () => {
        this.loadingPosts = false;
        this.error = 'Impossible de charger les discussions.';
      }
    });
  }

  filterBy(tag: string | null): void {
    this.activeTag = this.activeTag === tag ? null : tag;
    this.postPage = 1;
    this.loadPosts();
  }

  // ── Classement ──
  get podium(): LearnerRank[] {
    const top = (this.leaderboard?.learners || []).slice(0, 3);
    // Ordre d'affichage du podium : 2e, 1er, 3e
    return [top[1], top[0], top[2]].filter((x): x is LearnerRank => !!x);
  }

  get others(): LearnerRank[] {
    return (this.leaderboard?.learners || []).slice(3);
  }

  get meOutsideTop(): boolean {
    const me = this.leaderboard?.myRank;
    return !!me && !(this.leaderboard?.learners || []).some((l) => l.me);
  }

  get maxTeacherLearners(): number {
    return Math.max(1, ...(this.leaderboard?.teachers || []).map((t) => t.learners));
  }

  stars(rating: number | null): number[] {
    const value = Math.round(rating || 0);
    return [1, 2, 3, 4, 5].map((n) => (n <= value ? 1 : 0));
  }

  // ── Nouveau sujet ──
  publish(): void {
    this.publishError = '';
    if (this.newTitle.trim().length < 5) {
      this.publishError = 'Donnez un titre à votre sujet (5 caractères minimum).';
      return;
    }
    if (this.newContent.trim().length < 5) {
      this.publishError = 'Écrivez votre message.';
      return;
    }
    this.publishing = true;
    this.communityService.createPost(this.newTitle.trim(), this.newTag, this.newContent.trim()).subscribe({
      next: (post) => {
        this.publishing = false;
        this.posts = [post, ...this.posts];
        this.postPage = 1;
        this.newTitle = '';
        this.newContent = '';
        this.composerOpen = false;
        this.pointsService.showGain(5, 'Nouveau sujet dans la communauté');
      },
      error: (err) => {
        this.publishing = false;
        this.publishError = err?.error?.message || 'Impossible de publier votre message.';
      }
    });
  }

  // ── Réponses ──
  startReply(post: CommunityPost): void {
    this.replyingTo = this.replyingTo === post.id ? null : post.id;
    this.replyDraft = '';
  }

  sendReply(target: CommunityPost): void {
    const content = this.replyDraft.trim();
    if (!content) {
      return;
    }
    this.sendingReply = true;
    this.communityService.reply(target.id, content).subscribe({
      next: (root) => {
        this.sendingReply = false;
        this.replyingTo = null;
        this.replyDraft = '';
        this.posts = this.posts.map((p) => (p.id === root.id ? root : p));
        this.expanded[root.id] = true;
        this.pointsService.showGain(2, 'Réponse dans la communauté');
      },
      error: () => (this.sendingReply = false)
    });
  }

  visibleReplies(post: CommunityPost): CommunityPost[] {
    return this.expanded[post.id] ? post.replies : post.replies.slice(0, 2);
  }

  // ── « J'aime » et suppression ──
  toggleLike(post: CommunityPost): void {
    // Mise à jour immédiate, corrigée par la réponse du serveur.
    post.likedByMe = !post.likedByMe;
    post.likes += post.likedByMe ? 1 : -1;
    this.communityService.toggleLike(post.id).subscribe({
      next: (result) => {
        post.likes = result.likes;
        post.likedByMe = result.liked;
      },
      error: () => {
        post.likedByMe = !post.likedByMe;
        post.likes += post.likedByMe ? 1 : -1;
      }
    });
  }

  remove(post: CommunityPost): void {
    if (!confirm('Supprimer ce message ?')) {
      return;
    }
    this.communityService.deletePost(post.id).subscribe({
      next: () => {
        if (!post.parentId) {
          this.posts = this.posts.filter((p) => p.id !== post.id);
        } else {
          this.loadPosts();
        }
      }
    });
  }

  // ── Affichage ──
  avatar(id: number, version?: string | null): string | null {
    return this.communityService.avatarUrl(id, version);
  }

  initials(name: string): string {
    return (name || '?').split(/\s+/).filter(Boolean).slice(0, 2).map((s) => s[0]).join('').toUpperCase();
  }

  formatPoints(value: number): string {
    return (value || 0).toLocaleString('fr-FR');
  }

  timeAgo(value: string): string {
    const minutes = Math.round((Date.now() - new Date(value).getTime()) / 60000);
    if (minutes < 1) { return 'à l\'instant'; }
    if (minutes < 60) { return `il y a ${minutes} min`; }
    const hours = Math.round(minutes / 60);
    if (hours < 24) { return `il y a ${hours} h`; }
    const days = Math.round(hours / 24);
    if (days === 1) { return 'hier'; }
    if (days < 30) { return `il y a ${days} jours`; }
    return new Date(value).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' });
  }

  trackById(_: number, item: { id: number }): number {
    return item.id;
  }
}
