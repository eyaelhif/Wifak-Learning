import { ChangeDetectionStrategy, Component, Input } from '@angular/core';

/** Une famille de tracés de l'orbe : même couleur, même sens de rotation. */
interface OrbLayer {
  paths: string[];
  stroke: string;
  opacity: number;
  className: string;
}

/**
 * Orbe animé de l'assistant IA : une couronne de fines lignes ondulées
 * (bleues et rouges) qui tournent en sens opposés, sans point central.
 *
 * Les tracés sont calculés une seule fois (courbes polaires
 * r(θ) = R + A·sin(kθ + φ)) puis animés uniquement en CSS (rotation et
 * légère respiration), ce qui reste fluide et ne sollicite pas Angular.
 * Quand `active` est vrai (l'assistant réfléchit), la rotation accélère.
 */
@Component({
  selector: 'app-assistant-orb',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="orb" [class.is-active]="active" [style.width.px]="size" [style.height.px]="size">
      <svg viewBox="-100 -100 200 200" aria-hidden="true" focusable="false">
        <g *ngFor="let layer of layers" [attr.class]="layer.className"
           fill="none" [attr.stroke]="layer.stroke" [attr.stroke-opacity]="layer.opacity"
           stroke-width="0.3" stroke-linejoin="round">
          <path *ngFor="let d of layer.paths" [attr.d]="d"></path>
        </g>
      </svg>
    </div>
  `,
  styles: [`
    :host { display: inline-block; }
    .orb {
      position: relative;
      transition: width .4s ease, height .4s ease;
      animation: orb-breathe 6s ease-in-out infinite;
    }
    svg { width: 100%; height: 100%; overflow: visible; display: block; }
    g { transform-box: view-box; transform-origin: 0 0; }
    .spin-a { animation: orb-spin 26s linear infinite; }
    .spin-b { animation: orb-spin-rev 34s linear infinite; }
    .spin-c { animation: orb-spin 44s linear infinite; }
    .is-active .spin-a { animation-duration: 6s; }
    .is-active .spin-b { animation-duration: 8s; }
    .is-active .spin-c { animation-duration: 11s; }
    .is-active { animation-duration: 1.6s; }
    @keyframes orb-spin { to { transform: rotate(360deg); } }
    @keyframes orb-spin-rev { to { transform: rotate(-360deg); } }
    @keyframes orb-breathe {
      0%, 100% { transform: scale(1); }
      50% { transform: scale(1.04); }
    }
    @media (prefers-reduced-motion: reduce) {
      .orb, .spin-a, .spin-b, .spin-c { animation: none; }
    }
  `]
})
export class AssistantOrbComponent {
  /** Diamètre de l'orbe en pixels. */
  @Input() size = 180;
  /** Accélère la rotation pendant que l'assistant prépare sa réponse. */
  @Input() active = false;

  readonly layers: OrbLayer[] = [
    // Ruban bleu principal : 5 lobes, rotation horaire.
    { paths: AssistantOrbComponent.ribbon(44, 5, 60, 15, 0), stroke: '#2f6fc4', opacity: 0.5, className: 'spin-a' },
    // Ruban rouge entrelacé : lobes décalés, rotation anti-horaire.
    { paths: AssistantOrbComponent.ribbon(36, 5, 58, 17, Math.PI / 5), stroke: '#e0566b', opacity: 0.42, className: 'spin-b' },
    // Voile bleu clair à 6 lobes pour la profondeur.
    { paths: AssistantOrbComponent.ribbon(28, 6, 62, 11, Math.PI / 3), stroke: '#7fa6dc', opacity: 0.38, className: 'spin-c' },
  ];

  /**
   * Génère `count` courbes fermées légèrement décalées les unes des autres :
   * superposées, elles donnent l'effet de ruban torsadé en fils fins.
   */
  private static ribbon(count: number, lobes: number, radius: number, amplitude: number, phase: number): string[] {
    const paths: string[] = [];
    const steps = 160;
    for (let i = 0; i < count; i++) {
      const t = i / count;
      const shift = phase + t * 0.9;                       // torsion du ruban
      const amp = amplitude * (0.55 + 0.45 * Math.cos(t * Math.PI * 2));
      const r0 = radius + Math.sin(t * Math.PI * 2) * 4;   // épaisseur du ruban
      const tilt = t * 0.35;                               // légère rotation de chaque fil
      let d = '';
      for (let s = 0; s <= steps; s++) {
        const theta = (s / steps) * Math.PI * 2;
        const r = r0 + amp * Math.sin(lobes * theta + shift);
        const x = r * Math.cos(theta + tilt);
        const y = r * Math.sin(theta + tilt);
        d += (s === 0 ? 'M' : 'L') + x.toFixed(2) + ' ' + y.toFixed(2);
      }
      paths.push(d + 'Z');
    }
    return paths;
  }
}
