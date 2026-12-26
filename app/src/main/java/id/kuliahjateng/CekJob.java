package id.kuliahjateng;

import android.app.*;
import android.app.job.*;
import android.content.*;
import android.net.Uri;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.time.*;
import java.time.temporal.ChronoUnit;
import java.util.*;
import org.json.*;

public class CekJob extends JobService {
    static void buatKanal(Context c) {
        c.getSystemService(NotificationManager.class).createNotificationChannel(
            new NotificationChannel("info", "Info kuliah", NotificationManager.IMPORTANCE_DEFAULT));
    }

    @Override public boolean onStartJob(JobParameters p) {
        new Thread(() -> {
            boolean gagal = false;
            try { cek(); } catch (Exception e) { gagal = true; }
            jobFinished(p, gagal);
        }).start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters p) { return true; }

    private void cek() throws Exception {
        String alamat = getString(R.string.alamat);
        HttpURLConnection h = (HttpURLConnection) new URL(alamat + "data.json?t="
            + System.currentTimeMillis()).openConnection();
        h.setConnectTimeout(20000);
        h.setReadTimeout(20000);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (InputStream in = h.getInputStream()) {
            byte[] buf = new byte[8192];
            for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
        }
        JSONObject data = new JSONObject(new String(out.toByteArray(), StandardCharsets.UTF_8));
        buatKanal(this);
        SharedPreferences sp = getSharedPreferences("cek", MODE_PRIVATE);
        Set<String> lama = new HashSet<>(sp.getStringSet("id", new HashSet<>()));
        boolean pertama = !sp.contains("id");

        JSONArray item = data.getJSONArray("item");
        int terkirim = 0;
        for (int i = 0; i < item.length(); i++) {
            JSONObject x = item.getJSONObject(i);
            if (lama.add(x.getString("id")) && !pertama && terkirim++ < 8)
                notif(x.getString("id"), x.getString("sumber"), x.getString("judul"), x.getString("link"));
        }

        LocalDate hari = LocalDate.now(ZoneId.of("Asia/Jakarta"));
        JSONObject jadwal = data.getJSONObject("jadwal");
        for (Iterator<String> it = jadwal.keys(); it.hasNext(); ) {
            String tgl = it.next();
            long sisa = ChronoUnit.DAYS.between(hari, LocalDate.parse(tgl));
            for (int batas : new int[]{0, 1, 3, 7}) {
                if (sisa >= 0 && sisa <= batas) {
                    if (lama.add("ingat|" + tgl + "|" + batas))
                        notif("ingat" + tgl, sisa == 0 ? "Hari ini" : sisa + " hari lagi",
                              jadwal.getString(tgl), alamat);
                    break;
                }
            }
        }
        sp.edit().putStringSet("id", lama).apply();
    }

    private void notif(String id, String judul, String isi, String link) {
        PendingIntent buka = PendingIntent.getActivity(this, id.hashCode(),
            new Intent(Intent.ACTION_VIEW, Uri.parse(link)), PendingIntent.FLAG_IMMUTABLE);
        getSystemService(NotificationManager.class).notify(id.hashCode(),
            new Notification.Builder(this, "info")
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle(judul).setContentText(isi)
                .setStyle(new Notification.BigTextStyle().bigText(isi))
                .setContentIntent(buka).setAutoCancel(true).build());
    }
}
