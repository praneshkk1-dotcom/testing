package self.research.ontology.common;

import com.auth0.jwt.JWT;
import com.auth0.jwt.algorithms.Algorithm;
import com.auth0.jwt.interfaces.DecodedJWT;

import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.Date;
import java.util.Map;

public final class SessionJwt {
    private static final int MAX_LENGTH = 16384;
    private static final Duration REFRESH_GRACE = Duration.ofHours(24);

    private SessionJwt() {}

    public static SecretKey key(String base64) {
        byte[] bytes;
        try {
            bytes = Base64.getDecoder().decode(base64);
        } catch (RuntimeException invalid) {
            throw new IllegalArgumentException("Invalid signing key");
        }
        if (bytes.length < 32) {
            throw new IllegalArgumentException("Invalid signing key");
        }
        return new SecretKeySpec(bytes, "HmacSHA256");
    }

    public static String issue(String secret, Map<String, Object> claims, String subject, long lifetimeMillis) {
        Instant now = Instant.now();
        String token = JWT.create().withPayload(claims).withSubject(subject)
                .withIssuedAt(now).withExpiresAt(now.plusMillis(lifetimeMillis))
                .sign(Algorithm.HMAC256(key(secret).getEncoded()));
        if (token.length() > MAX_LENGTH) {
            throw new IllegalArgumentException("Session exceeds size limit");
        }
        return token;
    }

    public static Claims verify(String token, SecretKey key) {
        return verify(token, key, Clock.systemUTC(), Duration.ZERO);
    }

    public static String refreshSubject(String token, String secret) {
        return verify(token, key(secret), Clock.systemUTC(), REFRESH_GRACE).getSubject();
    }

    static Claims verify(String token, SecretKey key, Clock clock, Duration grace) {
        try {
            if (token == null || token.length() > MAX_LENGTH || key.getEncoded().length < 32) {
                throw invalid();
            }
            int separator = token.lastIndexOf('.');
            if (separator < 0 || token.length() - separator != 44) {
                throw invalid();
            }
            String signature = token.substring(separator + 1);
            byte[] raw = Base64.getUrlDecoder().decode(signature);
            if (!signature.equals(Base64.getUrlEncoder().withoutPadding().encodeToString(raw))) {
                throw invalid();
            }
            DecodedJWT jwt = JWT.decode(token);
            if (!"HS256".equals(jwt.getAlgorithm()) || !jwt.getHeaderClaim("zip").isMissing()
                    || !jwt.getHeaderClaim("crit").isMissing() || !jwt.getHeaderClaim("b64").isMissing()) {
                throw invalid();
            }
            Algorithm.HMAC256(key.getEncoded()).verify(jwt);
            Instant now = clock.instant();
            Instant expiration = timestamp(jwt, "exp");
            Instant notBefore = timestamp(jwt, "nbf");
            if ((expiration != null && now.isAfter(expiration.plus(grace)))
                    || (notBefore != null && now.isBefore(notBefore))
                    || (!grace.isZero() && (expiration == null || jwt.getSubject() == null || jwt.getSubject().isBlank()))) {
                throw invalid();
            }
            return new Claims(jwt);
        } catch (RuntimeException rejected) {
            throw invalid();
        }
    }

    private static Instant timestamp(DecodedJWT jwt, String name) {
        var claim = jwt.getClaim(name);
        if (claim.isMissing()) {
            return null;
        }
        Object seconds = claim.as(Object.class);
        if (!(seconds instanceof Long || seconds instanceof Integer)) {
            throw invalid();
        }
        return Instant.ofEpochSecond(((Number) seconds).longValue());
    }

    private static IllegalArgumentException invalid() {
        return new IllegalArgumentException("Invalid or expired token");
    }

    public static final class Claims {
        private final DecodedJWT verified;

        private Claims(DecodedJWT verified) {
            this.verified = verified;
        }

        public String getSubject() {
            return verified.getSubject();
        }

        public Date getExpiration() {
            return verified.getExpiresAt();
        }

        public Object get(String name) {
            return verified.getClaim(name).as(Object.class);
        }

        public <T> T get(String name, Class<T> type) {
            Object value = get(name);
            if (value != null && !type.isInstance(value)) {
                throw invalid();
            }
            return type.cast(value);
        }
    }
}
