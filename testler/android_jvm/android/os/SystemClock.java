package android.os;

/** Telefonsuz sınama için: bilgisayarın saati. */
public class SystemClock {
    public static long elapsedRealtime() { return uptimeMillis(); }
    public static long uptimeMillis() { return System.nanoTime() / 1_000_000; }
}
