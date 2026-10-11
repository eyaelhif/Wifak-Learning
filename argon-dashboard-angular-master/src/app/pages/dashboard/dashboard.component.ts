import { Component, OnInit } from '@angular/core';

import { AuthService } from '../../services/auth.service';

@Component({
  selector: 'app-dashboard',
  templateUrl: './dashboard.component.html',
  styleUrls: ['./dashboard.component.scss']
})
export class DashboardComponent implements OnInit {
  pickedOption: number | null = null;

  dailyOptions = [
    'Des opérations répétées en montants ronds',
    'Plusieurs virements vers différentes juridictions',
    'Des dépôts fractionnés sous les seuils de déclaration',
    'Toutes les réponses ci-dessus'
  ];

  topLearners = [
    { rank: 1, avatar: 'YK', avatarBg: 'linear-gradient(135deg, #1b2b5e, #c0392b)', name: 'Yasmine Karoui', dept: 'Analyste conformité', xp: 3450, you: true },
    { rank: 2, avatar: 'SA', avatarBg: 'linear-gradient(135deg, #c0392b, #c9a84c)', name: 'Sarah Ahmed', dept: 'Risques', xp: 3210, you: false },
    { rank: 3, avatar: 'MH', avatarBg: 'linear-gradient(135deg, #c9a84c, #9f7f25)', name: 'Marwan Haddad', dept: 'Juridique', xp: 2950, you: false },
    { rank: 4, avatar: 'LO', avatarBg: 'linear-gradient(135deg, #1b2b5e, #2f7d78)', name: 'Layla Omar', dept: 'Operations', xp: 2840, you: false },
    { rank: 5, avatar: 'KN', avatarBg: 'linear-gradient(135deg, #171b2a, #777985)', name: 'Khaled Nasser', dept: 'Assistance', xp: 2650, you: false }
  ];

  recommendedCourses = [
    { id: 1, title: 'Connaissance client (KYC)', cover: 'assets/img/course-compliance.jpg', instructor: 'Dr. Hassan Mohammed' },
    { id: 2, title: 'Filtrage des sanctions', cover: 'assets/img/course-risk.jpg', instructor: 'Prof. Sarah Wilson' },
    { id: 3, title: 'Évaluation du risque client', cover: 'assets/img/course-digital.jpg', instructor: 'Ahmed Hassan' },
    { id: 4, title: 'Protection des données personnelles', cover: 'assets/img/course-leadership.jpg', instructor: 'Dr. Emily Brown' }
  ];

  trendingCourses = [
    {
      id: 1,
      title: 'Les essentiels de la LBA',
      cover: 'assets/img/course-compliance.jpg',
      instructor: 'Dr. Hassan Mohammed',
      category: 'Conformité',
      enrolled: 5420,
      duration: '4 h 30',
      progress: 65
    },
    {
      id: 2,
      title: 'KYC avancé',
      cover: 'assets/img/course-risk.jpg',
      instructor: 'Prof. Sarah Wilson',
      category: 'Conformité',
      enrolled: 4890,
      duration: '3 h 15',
      progress: 45
    },
    {
      id: 3,
      title: 'Cadres d\'évaluation des risques',
      cover: 'assets/img/course-digital.jpg',
      instructor: 'Ahmed Hassan',
      category: 'Gestion des risques',
      enrolled: 3250,
      duration: '5 h 20',
      progress: 30
    },
    {
      id: 4,
      title: 'Actualités réglementaires 2024',
      cover: 'assets/img/course-leadership.jpg',
      instructor: 'Dr. Emily Brown',
      category: 'Réglementation',
      enrolled: 2890,
      duration: '2 h 45',
      progress: 80
    }
  ];



  selectOption(index: number): void {
    if (this.pickedOption === null) {
      this.pickedOption = index;
    }
  }

  formatNumber(num: number): string {
    return num.toLocaleString('fr-FR');
  }

  /** Date du jour en français, ex. « Lundi 5 octobre 2026 ». */
  readonly today: string;
  readonly firstName: string;

  constructor(private authService: AuthService) {
    const date = new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
    this.today = date.charAt(0).toUpperCase() + date.slice(1);
    const fullName = this.authService.getCurrentUser()?.fullName || '';
    this.firstName = fullName.trim().split(/\s+/)[0] || '';
  }

  ngOnInit() {}


}
