package self.research.ontology.owlEditor.config;

import self.research.ontology.common.SessionJwt.Claims;
import self.research.ontology.common.SessionJwt;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Component
public class JwtVerifier {

    private static final String BEARER_PREFIX = "Bearer ";

    private final String secret;

    public JwtVerifier(@Value("${jwt.secret:}") String secret) {
        this.secret = secret;
    }

    public boolean configured() {
        return secret != null && !secret.isBlank();
    }

    public static boolean isBearer(String authHeader) {
        return authHeader != null && authHeader.startsWith(BEARER_PREFIX);
    }

    public Claims verify(String authHeader) {
        Claims claims = SessionJwt.verify(authHeader.substring(BEARER_PREFIX.length()).trim(), SessionJwt.key(secret));
        if (claims.getSubject() == null || claims.getSubject().isBlank()) {
            throw new IllegalArgumentException("missing subject");
        }
        return claims;
    }
}
