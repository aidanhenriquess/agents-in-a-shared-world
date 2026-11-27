package bench.mcrec;

/**
 * One output line. Built on the thread that saw the event, holding only plain values
 * (String, Number, Boolean, null, List, Map, arrays, Json.W refs). Encoded by the writer thread.
 */
final class Rec {
    long t;
    int tick;
    long seq;
    final String type;
    final Object[] kv; // key, value, key, value, ...

    Rec(String type, Object... kv) {
        this.type = type;
        this.kv = kv;
    }

    void encode(StringBuilder sb) {
        sb.append("{\"t\":").append(t).append(",\"tick\":").append(tick).append(",\"seq\":").append(seq)
                .append(",\"type\":");
        Json.str(sb, type);
        for (int i = 0; i + 1 < kv.length; i += 2) {
            sb.append(',');
            Json.str(sb, (String) kv[i]);
            sb.append(':');
            Json.write(sb, kv[i + 1]);
        }
        sb.append('}');
    }

    /** Body without t/tick/seq (used for setup_sha). */
    String bodyJson() {
        StringBuilder sb = new StringBuilder();
        sb.append("{\"type\":");
        Json.str(sb, type);
        for (int i = 0; i + 1 < kv.length; i += 2) {
            sb.append(',');
            Json.str(sb, (String) kv[i]);
            sb.append(':');
            Json.write(sb, kv[i + 1]);
        }
        sb.append('}');
        return sb.toString();
    }

    /** Player reference {"name":..,"uuid":..}; immutable, safe to share across threads. */
    static final class PRef implements Json.W {
        final String name;
        final String uuid;

        PRef(String name, String uuid) {
            this.name = name;
            this.uuid = uuid;
        }

        @Override
        public void writeJson(StringBuilder sb) {
            sb.append("{\"name\":");
            Json.str(sb, name);
            sb.append(",\"uuid\":");
            Json.str(sb, uuid);
            sb.append('}');
        }
    }

    /** Non-player entity reference {"eid":..,"type":..}. */
    static final class ERef implements Json.W {
        final int eid;
        final String type;

        ERef(int eid, String type) {
            this.eid = eid;
            this.type = type;
        }

        @Override
        public void writeJson(StringBuilder sb) {
            sb.append("{\"eid\":").append(eid).append(",\"type\":");
            Json.str(sb, type);
            sb.append('}');
        }
    }
}
