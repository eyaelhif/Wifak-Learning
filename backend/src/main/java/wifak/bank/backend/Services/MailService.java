package wifak.bank.backend.Services;

import jakarta.mail.internet.InternetAddress;
import jakarta.mail.internet.MimeMessage;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.ClassPathResource;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.mail.javamail.MimeMessageHelper;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.concurrent.CompletableFuture;

/**
 * Envoi des e-mails de Wifak Learning (demande de validation à l'administrateur,
 * réponse au formateur).
 *
 * Les messages sont en HTML (modèle {@link MailTemplate}) avec le logo
 * Wifak Bank intégré (src/main/resources/mail/wifak-logo.png), plus une
 * version texte pour les messageries qui n'affichent pas le HTML.
 *
 * Les e-mails ne partent que si le serveur SMTP est configuré dans
 * application.properties (spring.mail.host, username, password…). Sans
 * configuration, l'envoi est simplement ignoré (et journalisé) : les
 * notifications du backoffice continuent de fonctionner.
 * L'envoi se fait en arrière-plan pour ne pas ralentir la requête.
 */
@Service
public class MailService {

    private static final String LOGO_PATH = "mail/wifak-logo.png";

    private final ObjectProvider<JavaMailSender> mailSenderProvider;

    @Value("${app.mail.from:${spring.mail.username:}}")
    private String from;

    @Value("${app.mail.from-name:Wifak Learning}")
    private String fromName;

    @Value("${app.mail.enabled:true}")
    private boolean enabled;

    public MailService(ObjectProvider<JavaMailSender> mailSenderProvider) {
        this.mailSenderProvider = mailSenderProvider;
    }

    /** Envoie un e-mail mis en forme (HTML + logo + version texte). */
    public void send(List<String> recipients, String subject, MailTemplate template) {
        List<String> to = recipients == null ? List.of()
                : recipients.stream().filter(r -> r != null && r.contains("@")).map(String::trim).distinct().toList();
        if (to.isEmpty()) {
            return;
        }
        JavaMailSender sender = mailSenderProvider.getIfAvailable();
        if (!enabled || sender == null) {
            System.out.println("[MAIL] Envoi désactivé (SMTP non configuré) : « " + subject + " » -> " + to);
            return;
        }
        String html = template.toHtml();
        String text = template.toText();
        CompletableFuture.runAsync(() -> {
            try {
                MimeMessage message = sender.createMimeMessage();
                MimeMessageHelper helper = new MimeMessageHelper(message, true, "UTF-8");
                if (from != null && !from.isBlank()) {
                    helper.setFrom(new InternetAddress(from.trim(), fromName, "UTF-8"));
                }
                helper.setTo(to.toArray(new String[0]));
                helper.setSubject(subject);
                helper.setText(text, html);
                ClassPathResource logo = new ClassPathResource(LOGO_PATH);
                if (logo.exists()) {
                    // Le logo doit être ajouté après setText.
                    helper.addInline(MailTemplate.LOGO_CID, logo, "image/png");
                }
                sender.send(message);
                System.out.println("[MAIL] Envoyé : « " + subject + " » -> " + to);
            } catch (Exception ex) {
                System.out.println("[MAIL] Échec de l'envoi « " + subject + " » : " + ex.getMessage());
            }
        });
    }

    /** Message simple : le texte est placé dans le modèle Wifak Learning. */
    public void send(List<String> recipients, String subject, String body) {
        MailTemplate template = MailTemplate.create(subject).preheader(body);
        for (String paragraph : body.split("\\n\\s*\\n")) {
            if (!paragraph.isBlank()) {
                template.paragraph(paragraph.trim());
            }
        }
        send(recipients, subject, template);
    }
}
