package android.os;

import java.util.concurrent.*;

/** Testte ana iş parçacığının yerini tutan basit sıra (yalnızca Cloud.kt ve Net.kt'nin kullandığı işlevler). */
public class Handler {
    private final ScheduledExecutorService sira = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t = new Thread(r, "ana"); t.setDaemon(true); return t;
    });
    public final boolean post(Runnable r) { sira.execute(() -> calis(r)); return true; }
    public final boolean postDelayed(Runnable r, long ms) { sira.schedule(() -> calis(r), ms, TimeUnit.MILLISECONDS); return true; }
    private static void calis(Runnable r) { try { r.run(); } catch (Throwable t) { t.printStackTrace(); } }
}
