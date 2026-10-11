import { Component, Input, OnChanges } from '@angular/core';

import { DayValue } from '../../../services/statistics.service';

interface Bar {
  date: string;
  value: number;
  height: number;   // % de la hauteur du graphique
  label: string;    // date affichée sous l'axe (une sur cinq)
  tooltipDate: string;
}

/**
 * Histogramme quotidien (30 jours), une seule série : barres fines à bout
 * arrondi, grille discrète, info-bulle au survol et tableau accessible.
 */
@Component({
  selector: 'app-bar-chart',
  templateUrl: './bar-chart.component.html',
  styleUrls: ['./bar-chart.component.scss']
})
export class BarChartComponent implements OnChanges {
  @Input() data: DayValue[] = [];
  /** Unité affichée dans l'info-bulle (« connexions », « points »…). */
  @Input() unit = '';
  @Input() ariaLabel = 'Histogramme';
  @Input() height = 220;

  bars: Bar[] = [];
  max = 0;
  total = 0;
  gridValues: number[] = [];
  hovered: Bar | null = null;
  showTable = false;

  ngOnChanges(): void {
    const values = (this.data || []).map((d) => d.value || 0);
    const rawMax = Math.max(0, ...values);
    this.max = this.niceMax(rawMax);
    this.total = values.reduce((a, b) => a + b, 0);
    this.gridValues = this.max ? [this.max, Math.round(this.max / 2), 0] : [0];
    const n = (this.data || []).length;
    this.bars = (this.data || []).map((d, i) => {
      const date = new Date(d.date + 'T00:00:00');
      return {
        date: d.date,
        value: d.value || 0,
        height: this.max ? Math.max((d.value || 0) > 0 ? 2 : 0, ((d.value || 0) / this.max) * 100) : 0,
        label: i % 5 === 0 || i === n - 1 ? date.toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit' }) : '',
        tooltipDate: date.toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' })
      };
    });
  }

  /** Arrondit le maximum de l'axe à une valeur « ronde » (1, 2, 5, 10, 20, 50…). */
  private niceMax(value: number): number {
    if (value <= 0) {
      return 0;
    }
    const power = Math.pow(10, Math.floor(Math.log10(value)));
    for (const step of [1, 2, 2.5, 5, 10]) {
      if (value <= step * power) {
        return Math.max(1, Math.round(step * power));
      }
    }
    return Math.ceil(value);
  }

  formatValue(value: number): string {
    return value.toLocaleString('fr-FR');
  }
}
