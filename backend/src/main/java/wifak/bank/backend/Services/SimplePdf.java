package wifak.bank.backend.Services;

import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.Charset;
import java.nio.charset.CharsetEncoder;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.zip.Deflater;

/**
 * Petit générateur de PDF sans dépendance externe (format A4 portrait).
 *
 * Il sait dessiner du texte (Helvetica / Helvetica-Bold, accents français
 * compris grâce à l'encodage WinAnsi), des rectangles, des lignes et des
 * images (le logo). Les coordonnées sont exprimées en points depuis le coin
 * HAUT-GAUCHE de la page (y vers le bas), comme dans une mise en page web.
 */
public class SimplePdf {

    public static final float PAGE_WIDTH = 595.28f;
    public static final float PAGE_HEIGHT = 841.89f;

    private static final Charset WIN_ANSI = Charset.forName("windows-1252");

    private static final int[] HELVETICA = {
            278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
            556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
            1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
            667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
            333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
            556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584, 761,
            556, 0, 222, 556, 333, 1000, 556, 556, 333, 1000, 667, 333, 1000, 0, 611, 0,
            0, 222, 222, 333, 333, 350, 556, 1000, 333, 1000, 500, 333, 944, 0, 500, 667,
            278, 333, 556, 556, 556, 556, 260, 556, 333, 737, 370, 556, 584, 333, 737, 333,
            400, 584, 333, 333, 333, 556, 537, 278, 333, 333, 365, 556, 834, 834, 834, 611,
            667, 667, 667, 667, 667, 667, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278,
            722, 722, 778, 778, 778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611,
            556, 556, 556, 556, 556, 556, 889, 500, 556, 556, 556, 556, 278, 278, 278, 278,
            556, 556, 556, 556, 556, 556, 556, 584, 611, 556, 556, 556, 556, 500, 556, 500
    };

    private static final int[] HELVETICA_BOLD = {
            278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278,
            556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611,
            975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778,
            667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556,
            333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611,
            611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584, 761,
            556, 0, 278, 556, 500, 1000, 556, 556, 333, 1000, 667, 333, 1000, 0, 611, 0,
            0, 278, 278, 500, 500, 350, 556, 1000, 333, 1000, 556, 333, 944, 0, 500, 667,
            278, 333, 556, 556, 556, 556, 280, 556, 333, 737, 370, 556, 584, 333, 737, 333,
            400, 584, 333, 333, 333, 611, 556, 278, 333, 333, 365, 556, 834, 834, 834, 611,
            722, 722, 722, 722, 722, 722, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278,
            722, 722, 778, 778, 778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611,
            556, 556, 556, 556, 556, 556, 889, 556, 556, 556, 556, 556, 278, 278, 278, 278,
            611, 611, 611, 611, 611, 611, 611, 584, 611, 611, 611, 611, 611, 556, 611, 556
    };
    private final List<StringBuilder> pages = new ArrayList<>();
    private final Map<String, byte[][]> images = new LinkedHashMap<>(); // nom -> {rgb, alpha}
    private final Map<String, int[]> imageSizes = new LinkedHashMap<>();
    private StringBuilder current;

    public SimplePdf() {
        newPage();
    }

    // ───────────────────────────── Pages ─────────────────────────────

    public void newPage() {
        current = new StringBuilder();
        pages.add(current);
    }

    public int pageCount() {
        return pages.size();
    }

    /** Dessine ensuite sur la page n (0 = première), par ex. pour les pieds de page. */
    public void selectPage(int index) {
        current = pages.get(index);
    }

    // ───────────────────────────── Formes ─────────────────────────────

    public void fillRect(float x, float y, float w, float h, int rgb) {
        current.append(color(rgb, false)).append(' ')
                .append(n(x)).append(' ').append(n(PAGE_HEIGHT - y - h)).append(' ')
                .append(n(w)).append(' ').append(n(h)).append(" re f\n");
    }

    public void strokeRect(float x, float y, float w, float h, int rgb, float lineWidth) {
        current.append(n(lineWidth)).append(" w ").append(color(rgb, true)).append(' ')
                .append(n(x)).append(' ').append(n(PAGE_HEIGHT - y - h)).append(' ')
                .append(n(w)).append(' ').append(n(h)).append(" re S\n");
    }

    /** Rectangle plein à coins arrondis (rayon r). */
    public void fillRoundRect(float x, float y, float w, float h, float r, int rgb) {
        r = Math.min(r, Math.min(w, h) / 2);
        float k = 0.5523f * r;
        float x0 = x, x1 = x + w, top = PAGE_HEIGHT - y, bottom = PAGE_HEIGHT - y - h;
        current.append(color(rgb, false)).append('\n')
                .append(n(x0 + r)).append(' ').append(n(bottom)).append(" m\n")
                .append(n(x1 - r)).append(' ').append(n(bottom)).append(" l\n")
                .append(n(x1 - r + k)).append(' ').append(n(bottom)).append(' ')
                .append(n(x1)).append(' ').append(n(bottom + r - k)).append(' ')
                .append(n(x1)).append(' ').append(n(bottom + r)).append(" c\n")
                .append(n(x1)).append(' ').append(n(top - r)).append(" l\n")
                .append(n(x1)).append(' ').append(n(top - r + k)).append(' ')
                .append(n(x1 - r + k)).append(' ').append(n(top)).append(' ')
                .append(n(x1 - r)).append(' ').append(n(top)).append(" c\n")
                .append(n(x0 + r)).append(' ').append(n(top)).append(" l\n")
                .append(n(x0 + r - k)).append(' ').append(n(top)).append(' ')
                .append(n(x0)).append(' ').append(n(top - r + k)).append(' ')
                .append(n(x0)).append(' ').append(n(top - r)).append(" c\n")
                .append(n(x0)).append(' ').append(n(bottom + r)).append(" l\n")
                .append(n(x0)).append(' ').append(n(bottom + r - k)).append(' ')
                .append(n(x0 + r - k)).append(' ').append(n(bottom)).append(' ')
                .append(n(x0 + r)).append(' ').append(n(bottom)).append(" c\nf\n");
    }

    public void line(float x1, float y1, float x2, float y2, int rgb, float lineWidth) {
        current.append(n(lineWidth)).append(" w ").append(color(rgb, true)).append(' ')
                .append(n(x1)).append(' ').append(n(PAGE_HEIGHT - y1)).append(" m ")
                .append(n(x2)).append(' ').append(n(PAGE_HEIGHT - y2)).append(" l S\n");
    }

    // ───────────────────────────── Texte ─────────────────────────────

    /** Écrit un texte ; y = ligne de base (en partant du haut de la page). */
    public void text(float x, float y, String value, boolean bold, float size, int rgb) {
        String clean = clean(value);
        if (clean.isEmpty()) {
            return;
        }
        current.append("BT ").append(color(rgb, false)).append(' ')
                .append(bold ? "/F2 " : "/F1 ").append(n(size)).append(" Tf ")
                .append(n(x)).append(' ').append(n(PAGE_HEIGHT - y)).append(" Td (")
                .append(escape(clean)).append(") Tj ET\n");
    }

    /** Texte aligné à droite sur la position x. */
    public void textRight(float x, float y, String value, boolean bold, float size, int rgb) {
        text(x - width(value, bold, size), y, value, bold, size, rgb);
    }

    /** Texte centré sur la position x. */
    public void textCenter(float x, float y, String value, boolean bold, float size, int rgb) {
        text(x - width(value, bold, size) / 2, y, value, bold, size, rgb);
    }

    public float width(String value, boolean bold, float size) {
        byte[] bytes = encode(clean(value));
        int[] table = bold ? HELVETICA_BOLD : HELVETICA;
        float total = 0;
        for (byte b : bytes) {
            int code = b & 0xFF;
            total += code >= 32 ? table[code - 32] : 0;
        }
        return total * size / 1000f;
    }

    /** Découpe un texte en lignes qui tiennent dans maxWidth. */
    public List<String> wrap(String value, boolean bold, float size, float maxWidth) {
        List<String> lines = new ArrayList<>();
        if (value == null) {
            return lines;
        }
        for (String paragraph : clean(value).split("\n")) {
            StringBuilder line = new StringBuilder();
            for (String word : paragraph.trim().split(" +")) {
                if (word.isEmpty()) {
                    continue;
                }
                String candidate = line.length() == 0 ? word : line + " " + word;
                if (width(candidate, bold, size) <= maxWidth) {
                    line.setLength(0);
                    line.append(candidate);
                    continue;
                }
                if (line.length() > 0) {
                    lines.add(line.toString());
                    line.setLength(0);
                }
                // Mot plus long que la ligne : on le coupe.
                while (width(word, bold, size) > maxWidth && word.length() > 1) {
                    int cut = word.length() - 1;
                    while (cut > 1 && width(word.substring(0, cut), bold, size) > maxWidth) {
                        cut--;
                    }
                    lines.add(word.substring(0, cut));
                    word = word.substring(cut);
                }
                line.append(word);
            }
            if (line.length() > 0) {
                lines.add(line.toString());
            }
        }
        return lines;
    }

    /** Raccourcit un texte (avec « … ») pour qu'il tienne dans maxWidth. */
    public String ellipsize(String value, boolean bold, float size, float maxWidth) {
        String clean = clean(value);
        if (width(clean, bold, size) <= maxWidth) {
            return clean;
        }
        String result = clean;
        while (result.length() > 1 && width(result + "…", bold, size) > maxWidth) {
            result = result.substring(0, result.length() - 1);
        }
        return result.trim() + "…";
    }

    // ───────────────────────────── Images ─────────────────────────────

    public void image(String name, BufferedImage source, float x, float y, float w, float h) {
        if (!images.containsKey(name)) {
            int width = source.getWidth();
            int height = source.getHeight();
            byte[] rgb = new byte[width * height * 3];
            byte[] alpha = new byte[width * height];
            boolean hasAlpha = source.getColorModel().hasAlpha();
            int i = 0;
            int j = 0;
            for (int row = 0; row < height; row++) {
                for (int col = 0; col < width; col++) {
                    int argb = source.getRGB(col, row);
                    rgb[i++] = (byte) ((argb >> 16) & 0xFF);
                    rgb[i++] = (byte) ((argb >> 8) & 0xFF);
                    rgb[i++] = (byte) (argb & 0xFF);
                    alpha[j++] = (byte) ((argb >>> 24) & 0xFF);
                }
            }
            images.put(name, new byte[][]{deflate(rgb), hasAlpha ? deflate(alpha) : null});
            imageSizes.put(name, new int[]{width, height});
        }
        current.append("q ").append(n(w)).append(" 0 0 ").append(n(h)).append(' ')
                .append(n(x)).append(' ').append(n(PAGE_HEIGHT - y - h)).append(" cm /")
                .append(name).append(" Do Q\n");
    }

    // ───────────────────────────── Export ─────────────────────────────

    public byte[] toBytes(String title) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        List<Integer> offsets = new ArrayList<>();
        // Numéros d'objets : 1 catalogue, 2 pages, 3 police, 4 police grasse,
        // puis les images, puis pour chaque page : page + contenu, enfin infos.
        int imageStart = 5;
        Map<String, Integer> imageIds = new LinkedHashMap<>();
        int next = imageStart;
        for (String name : images.keySet()) {
            imageIds.put(name, next);
            next += images.get(name)[1] != null ? 2 : 1;
        }
        int firstPage = next;
        int infoId = firstPage + pages.size() * 2;

        write(out, "%PDF-1.4\n%âãÏÓ\n");

        StringBuilder kids = new StringBuilder();
        for (int p = 0; p < pages.size(); p++) {
            kids.append(firstPage + p * 2).append(" 0 R ");
        }
        object(out, offsets, 1, "<< /Type /Catalog /Pages 2 0 R >>");
        object(out, offsets, 2, "<< /Type /Pages /Kids [" + kids.toString().trim() + "] /Count " + pages.size() + " >>");
        object(out, offsets, 3, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>");
        object(out, offsets, 4, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>");

        StringBuilder xObjects = new StringBuilder();
        for (Map.Entry<String, Integer> entry : imageIds.entrySet()) {
            String name = entry.getKey();
            int id = entry.getValue();
            byte[][] data = images.get(name);
            int[] size = imageSizes.get(name);
            String smask = "";
            if (data[1] != null) {
                stream(out, offsets, id + 1, "<< /Type /XObject /Subtype /Image /Width " + size[0] + " /Height " + size[1]
                        + " /ColorSpace /DeviceGray /BitsPerComponent 8 /Filter /FlateDecode /Length " + data[1].length + " >>", data[1]);
                smask = " /SMask " + (id + 1) + " 0 R";
            }
            stream(out, offsets, id, "<< /Type /XObject /Subtype /Image /Width " + size[0] + " /Height " + size[1]
                    + " /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode" + smask
                    + " /Length " + data[0].length + " >>", data[0]);
            xObjects.append('/').append(name).append(' ').append(id).append(" 0 R ");
        }
        String resources = "<< /Font << /F1 3 0 R /F2 4 0 R >>"
                + (xObjects.length() > 0 ? " /XObject << " + xObjects + ">>" : "") + " >>";

        for (int p = 0; p < pages.size(); p++) {
            int pageId = firstPage + p * 2;
            byte[] content = deflate(pages.get(p).toString().getBytes(StandardCharsets.ISO_8859_1));
            object(out, offsets, pageId, "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 " + n(PAGE_WIDTH) + " "
                    + n(PAGE_HEIGHT) + "] /Resources " + resources + " /Contents " + (pageId + 1) + " 0 R >>");
            stream(out, offsets, pageId + 1, "<< /Filter /FlateDecode /Length " + content.length + " >>", content);
        }
        object(out, offsets, infoId, "<< /Title " + unicodeString(title) + " /Producer (Wifak Learning) /Creator (Wifak Learning) >>");

        int xref = out.size();
        StringBuilder table = new StringBuilder("xref\n0 " + (infoId + 1) + "\n0000000000 65535 f \n");
        for (int id = 1; id <= infoId; id++) {
            table.append(String.format(Locale.ROOT, "%010d 00000 n \n", offsets.get(id - 1)));
        }
        table.append("trailer\n<< /Size ").append(infoId + 1).append(" /Root 1 0 R /Info ").append(infoId)
                .append(" 0 R >>\nstartxref\n").append(xref).append("\n%%EOF\n");
        write(out, table.toString());
        return out.toByteArray();
    }

    // ───────────────────────────── Outils ─────────────────────────────

    private void object(ByteArrayOutputStream out, List<Integer> offsets, int id, String body) {
        register(offsets, id, out.size());
        write(out, id + " 0 obj\n" + body + "\nendobj\n");
    }

    private void stream(ByteArrayOutputStream out, List<Integer> offsets, int id, String dictionary, byte[] data) {
        register(offsets, id, out.size());
        write(out, id + " 0 obj\n" + dictionary + "\nstream\n");
        out.write(data, 0, data.length);
        write(out, "\nendstream\nendobj\n");
    }

    private static void register(List<Integer> offsets, int id, int offset) {
        while (offsets.size() < id) {
            offsets.add(0);
        }
        offsets.set(id - 1, offset);
    }

    private static void write(ByteArrayOutputStream out, String value) {
        byte[] bytes = value.getBytes(StandardCharsets.ISO_8859_1);
        out.write(bytes, 0, bytes.length);
    }

    private static byte[] deflate(byte[] data) {
        Deflater deflater = new Deflater(Deflater.BEST_COMPRESSION);
        deflater.setInput(data);
        deflater.finish();
        ByteArrayOutputStream out = new ByteArrayOutputStream(Math.max(64, data.length / 2));
        byte[] buffer = new byte[8192];
        while (!deflater.finished()) {
            int count = deflater.deflate(buffer);
            out.write(buffer, 0, count);
        }
        deflater.end();
        return out.toByteArray();
    }

    /** Remplace les caractères absents de la police par un équivalent lisible. */
    private static String clean(String value) {
        if (value == null) {
            return "";
        }
        return value.replace(' ', ' ').replace(' ', ' ').replace('\t', ' ').replace('\r', ' ')
                .replace("→", "->").replace("←", "<-").replace("≤", "<=").replace("≥", ">=")
                .replace('‐', '-').replace('‑', '-').replace('−', '-')
                .replace('★', '*').replace('☆', '*').replace('●', '•');
    }

    private static byte[] encode(String value) {
        CharsetEncoder encoder = WIN_ANSI.newEncoder()
                .onMalformedInput(CodingErrorAction.REPLACE)
                .onUnmappableCharacter(CodingErrorAction.REPLACE)
                .replaceWith(new byte[]{'?'});
        try {
            ByteBuffer buffer = encoder.encode(CharBuffer.wrap(value));
            byte[] bytes = new byte[buffer.remaining()];
            buffer.get(bytes);
            return bytes;
        } catch (Exception ex) {
            return value.replaceAll("[^\\x20-\\x7E]", "?").getBytes(StandardCharsets.US_ASCII);
        }
    }

    /** Chaîne PDF « ( … ) » : encodage WinAnsi + échappement, en caractères 8 bits. */
    private static String escape(String value) {
        StringBuilder sb = new StringBuilder();
        for (byte b : encode(value)) {
            int code = b & 0xFF;
            if (code == '(' || code == ')' || code == '\\') {
                sb.append('\\').append((char) code);
            } else if (code < 32) {
                sb.append(' ');
            } else {
                sb.append((char) code);
            }
        }
        return sb.toString();
    }

    /** Chaîne PDF Unicode (UTF-16BE, en hexadécimal) pour les métadonnées. */
    private static String unicodeString(String value) {
        StringBuilder sb = new StringBuilder("<FEFF");
        for (char c : (value == null ? "" : value).toCharArray()) {
            sb.append(String.format(Locale.ROOT, "%04X", (int) c));
        }
        return sb.append('>').toString();
    }

    private static String color(int rgb, boolean stroke) {
        float r = ((rgb >> 16) & 0xFF) / 255f;
        float g = ((rgb >> 8) & 0xFF) / 255f;
        float b = (rgb & 0xFF) / 255f;
        return n(r) + " " + n(g) + " " + n(b) + (stroke ? " RG" : " rg");
    }

    private static String n(float value) {
        if (Math.abs(value - Math.round(value)) < 0.0005f) {
            return Integer.toString(Math.round(value));
        }
        return String.format(Locale.ROOT, "%.3f", value).replaceAll("0+$", "").replaceAll("\\.$", "");
    }
}
