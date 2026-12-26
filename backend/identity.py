import os

import jwt
from fastapi import HTTPException, Request


def identity(request: Request):
    try:
        claims = jwt.decode(
            request.headers.get("authorization", "").removeprefix("Bearer "),
            os.environ["SERVICE_KEY"],
            algorithms=["HS256"],
            audience="support",
            issuer="careers-edge",
            options={"require": ["sub", "team", "role", "iat", "exp"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid service identity")
    if (
        request.path_params.get("portal", claims["role"].lower())
        != claims["role"].lower()
    ):
        raise HTTPException(403)
    return claims
