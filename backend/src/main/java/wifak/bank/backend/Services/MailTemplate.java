package wifak.bank.backend.Services;

import java.util.ArrayList;
import java.util.List;

/**
 * Modèle des e-mails Wifak Learning : en-tête avec le logo Wifak Bank,
 * titre, paragraphes, fiche récapitulative, remarque mise en valeur,
 * bouton d'action et pied de page.
 *
 * Le HTML est écrit « à l'ancienne » (tableaux, styles en ligne) pour
 * s'afficher correctement dans Gmail, Outlook, Hotmail et sur mobile.
 * Le logo est joint au message et affiché via « cid:wifakLogo ».
 *
 * Exemple :
 *   MailTemplate.create("Cours à valider")
 *       .greeting("Bonjour,")
 *       .paragraph("Aycha demande la publication de son cours.")
 *       .detail("Cours", "Gestion du risque crédit")
 *       .button("Ouvrir les validations", url)
 */
public class MailTemplate {

    /** Couleur d'un badge ou d'une remarque. */
    public enum Tone { INFO, SUCCESS, WARNING, DANGER }

    public static final String LOGO_CID = "wifakLogo";

    private static final String NAVY = "#1d4f91";
    private static final String CRIMSON = "#d42e44";
    private static final String GREY = "#8a9294";
    private static final String INK = "#1f2433";
    private static final String TEXT = "#4a5168";
    private static final String MUTED = "#8b90a0";

    private final String heading;
    private String preheader = "";
    private String greeting;
    private String badge;
    private Tone badgeTone = Tone.INFO;
    private final List<String> paragraphs = new ArrayList<>();
    private final List<String[]> details = new ArrayList<>();
    private String noteTitle;
    private String note;
    private Tone noteTone = Tone.INFO;
    private String buttonLabel;
    private String buttonUrl;
    private String closing = "L'équipe Wifak Learning";

    private MailTemplate(String heading) {
        this.heading = heading;
    }

    public static MailTemplate create(String heading) {
        return new MailTemplate(heading);
    }

    /** Texte d'aperçu affiché par la messagerie à côté de l'objet. */
    public MailTemplate preheader(String text) { this.preheader = text; return this; }
    public MailTemplate greeting(String text) { this.greeting = text; return this; }
    public MailTemplate badge(String text, Tone tone) { this.badge = text; this.badgeTone = tone; return this; }
    public MailTemplate paragraph(String text) { this.paragraphs.add(text); return this; }
    public MailTemplate detail(String label, String value) {
        if (value != null && !value.isBlank()) {
            this.details.add(new String[]{label, value});
        }
        return this;
    }
    public MailTemplate note(String title, String text, Tone tone) {
        this.noteTitle = title; this.note = text; this.noteTone = tone; return this;
    }
    public MailTemplate button(String label, String url) { this.buttonLabel = label; this.buttonUrl = url; return this; }
    public MailTemplate closing(String text) { this.closing = text; return this; }

    // ── Rendu ─────────────────────────────────────────────────────────

    /** Version texte (messageries qui n'affichent pas le HTML). */
    public String toText() {
        StringBuilder sb = new StringBuilder();
        if (greeting != null) sb.append(greeting).append("\n\n");
        sb.append(heading).append("\n\n");
        for (String p : paragraphs) sb.append(p).append("\n\n");
        for (String[] d : details) sb.append("• ").append(d[0]).append(" : ").append(d[1]).append('\n');
        if (!details.isEmpty()) sb.append('\n');
        if (note != null && !note.isBlank()) {
            sb.append(noteTitle == null ? "Remarque" : noteTitle).append(" :\n").append(note).append("\n\n");
        }
        if (buttonUrl != null) sb.append(buttonLabel).append(" : ").append(buttonUrl).append("\n\n");
        sb.append(closing).append("\n—\nWifak Learning · Wifak Bank\n")
          .append("Message envoyé automatiquement, merci de ne pas y répondre.");
        return sb.toString();
    }

    public String toHtml() {
        StringBuilder b = new StringBuilder(6000);
        b.append("<!DOCTYPE html><html lang=\"fr\"><head><meta charset=\"UTF-8\">")
         .append("<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">")
         .append("<title>").append(esc(heading)).append("</title></head>")
         .append("<body style=\"margin:0;padding:0;background:#f2f1ed;\">");

        // Texte d'aperçu (invisible dans le message)
        b.append("<div style=\"display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;\">")
         .append(esc(preheader)).append("</div>");

        b.append("<table role=\"presentation\" width=\"100%\" cellpadding=\"0\" cellspacing=\"0\" border=\"0\" style=\"background:#f2f1ed;\">")
         .append("<tr><td align=\"center\" style=\"padding:32px 12px;\">")
         .append("<table role=\"presentation\" width=\"600\" cellpadding=\"0\" cellspacing=\"0\" border=\"0\" ")
         .append("style=\"width:100%;max-width:600px;background:#ffffff;border-radius:14px;overflow:hidden;")
         .append("box-shadow:0 6px 24px rgba(29,79,145,.08);font-family:'Segoe UI',Roboto,Helvetica,Arial,sans-serif;\">");

        // Bandeau aux couleurs du logo (gris, rouge, bleu)
        b.append("<tr><td style=\"padding:0;\"><table role=\"presentation\" width=\"100%\" cellpadding=\"0\" cellspacing=\"0\" border=\"0\"><tr>")
         .append("<td height=\"6\" style=\"height:6px;line-height:6px;font-size:0;background:").append(GREY).append(";width:20%;\">&nbsp;</td>")
         .append("<td height=\"6\" style=\"height:6px;line-height:6px;font-size:0;background:").append(CRIMSON).append(";width:30%;\">&nbsp;</td>")
         .append("<td height=\"6\" style=\"height:6px;line-height:6px;font-size:0;background:").append(NAVY).append(";width:50%;\">&nbsp;</td>")
         .append("</tr></table></td></tr>");

        // En-tête : logo + nom de la plateforme
        b.append("<tr><td align=\"center\" style=\"padding:28px 32px 18px;border-bottom:1px solid #eeece6;\">")
         .append("<img src=\"cid:").append(LOGO_CID).append("\" width=\"62\" height=\"90\" alt=\"Wifak Bank\" ")
         .append("style=\"display:block;width:70px;height:102px;border:0;outline:none;\">")
         .append("<div style=\"margin-top:12px;font-size:12px;letter-spacing:3px;font-weight:700;color:").append(NAVY)
         .append(";text-transform:uppercase;\">Wifak Learning</div>")
         .append("<div style=\"margin-top:2px;font-size:12px;color:").append(MUTED).append(";\">Plateforme de formation de Wifak Bank</div>")
         .append("</td></tr>");

        // Corps
        b.append("<tr><td style=\"padding:30px 36px 8px;\">");
        if (badge != null) {
            String[] c = toneColors(badgeTone);
            b.append("<span style=\"display:inline-block;padding:5px 12px;border-radius:999px;font-size:12px;font-weight:700;")
             .append("letter-spacing:.3px;background:").append(c[1]).append(";color:").append(c[0]).append(";\">")
             .append(esc(badge)).append("</span>");
        }
        b.append("<h1 style=\"margin:").append(badge != null ? "14px" : "0").append(" 0 18px;font-size:22px;line-height:1.35;color:")
         .append(INK).append(";font-weight:700;\">").append(esc(heading)).append("</h1>");
        if (greeting != null) {
            b.append(p(greeting));
        }
        for (String text : paragraphs) {
            b.append(p(text));
        }

        // Fiche récapitulative
        if (!details.isEmpty()) {
            b.append("<table role=\"presentation\" width=\"100%\" cellpadding=\"0\" cellspacing=\"0\" border=\"0\" ")
             .append("style=\"margin:8px 0 22px;background:#f7f8fb;border:1px solid #e8eaf1;border-radius:10px;\">");
            for (int i = 0; i < details.size(); i++) {
                String[] d = details.get(i);
                String border = i == details.size() - 1 ? "" : "border-bottom:1px solid #e8eaf1;";
                b.append("<tr><td style=\"padding:11px 16px;font-size:13px;color:").append(MUTED).append(";width:38%;").append(border)
                 .append("\">").append(esc(d[0])).append("</td>")
                 .append("<td style=\"padding:11px 16px;font-size:14px;color:").append(INK).append(";font-weight:600;").append(border)
                 .append("\">").append(esc(d[1])).append("</td></tr>");
            }
            b.append("</table>");
        }

        // Remarque (motif du refus, modifications demandées…)
        if (note != null && !note.isBlank()) {
            String[] c = toneColors(noteTone);
            b.append("<table role=\"presentation\" width=\"100%\" cellpadding=\"0\" cellspacing=\"0\" border=\"0\" style=\"margin:0 0 22px;\">")
             .append("<tr><td style=\"padding:14px 18px;background:").append(c[1]).append(";border-left:4px solid ").append(c[0])
             .append(";border-radius:6px;\">")
             .append("<div style=\"font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.6px;color:").append(c[0])
             .append(";margin-bottom:6px;\">").append(esc(noteTitle == null ? "Remarque" : noteTitle)).append("</div>")
             .append("<div style=\"font-size:14px;line-height:1.6;color:").append(INK).append(";\">").append(escMultiline(note)).append("</div>")
             .append("</td></tr></table>");
        }

        // Bouton d'action
        if (buttonUrl != null) {
            b.append("<table role=\"presentation\" cellpadding=\"0\" cellspacing=\"0\" border=\"0\" style=\"margin:6px 0 26px;\"><tr>")
             .append("<td align=\"center\" bgcolor=\"").append(NAVY).append("\" style=\"border-radius:8px;\">")
             .append("<a href=\"").append(esc(buttonUrl)).append("\" target=\"_blank\" ")
             .append("style=\"display:inline-block;padding:13px 26px;font-size:15px;font-weight:700;color:#ffffff;")
             .append("text-decoration:none;border-radius:8px;\">").append(esc(buttonLabel)).append(" &rarr;</a>")
             .append("</td></tr></table>");
            b.append("<p style=\"margin:0 0 22px;font-size:12px;line-height:1.5;color:").append(MUTED).append(";\">")
             .append("Si le bouton ne fonctionne pas, copiez ce lien dans votre navigateur :<br>")
             .append("<a href=\"").append(esc(buttonUrl)).append("\" style=\"color:").append(NAVY).append(";word-break:break-all;\">")
             .append(esc(buttonUrl)).append("</a></p>");
        }

        b.append("<p style=\"margin:0 0 28px;font-size:15px;line-height:1.6;color:").append(TEXT).append(";\">")
         .append("Cordialement,<br><strong style=\"color:").append(INK).append(";\">").append(esc(closing)).append("</strong></p>");
        b.append("</td></tr>");

        // Pied de page
        b.append("<tr><td style=\"padding:20px 36px;background:#f7f6f2;border-top:1px solid #eeece6;\">")
         .append("<p style=\"margin:0;font-size:12px;line-height:1.6;color:").append(MUTED).append(";\">")
         .append("<strong style=\"color:").append(NAVY).append(";\">Wifak Bank</strong> &middot; Wifak Learning<br>")
         .append("Ce message a été envoyé automatiquement par la plateforme de formation. Merci de ne pas y répondre directement.")
         .append("</p></td></tr>");

        b.append("</table></td></tr></table></body></html>");
        return b.toString();
    }

    // ── Outils ────────────────────────────────────────────────────────

    private static String p(String text) {
        return "<p style=\"margin:0 0 16px;font-size:15px;line-height:1.65;color:" + TEXT + ";\">" + escMultiline(text) + "</p>";
    }

    /** {couleur du texte, couleur de fond} */
    private static String[] toneColors(Tone tone) {
        return switch (tone) {
            case SUCCESS -> new String[]{"#1f7a5c", "#e6f4ee"};
            case WARNING -> new String[]{"#9a6b0c", "#fbf3df"};
            case DANGER -> new String[]{"#b4232f", "#fbe9eb"};
            default -> new String[]{NAVY, "#e8eef8"};
        };
    }

    static String esc(String value) {
        if (value == null) {
            return "";
        }
        StringBuilder sb = new StringBuilder(value.length() + 16);
        for (char ch : value.toCharArray()) {
            switch (ch) {
                case '<' -> sb.append("&lt;");
                case '>' -> sb.append("&gt;");
                case '&' -> sb.append("&amp;");
                case '"' -> sb.append("&quot;");
                case '\'' -> sb.append("&#39;");
                default -> sb.append(ch);
            }
        }
        return sb.toString();
    }

    private static String escMultiline(String value) {
        return esc(value).replace("\r\n", "\n").replace("\n", "<br>");
    }
}
