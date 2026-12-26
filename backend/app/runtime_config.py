"""Fail-closed deployment settings; no I/O or credentials in error messages."""
from dataclasses import dataclass, field
import json
from typing import Mapping
from pathlib import PurePosixPath
import re
from urllib.parse import urlsplit
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


@dataclass(frozen=True)
class RuntimeConfig:
    environment: str
    database_url: str = field(repr=False)
    simulation: bool = False
    allow_create_all: bool = False
    integrated_lab: bool = False
    application_domain: str = 'combined_lab'
    commercial_writer_passwords: tuple[str,str] | None = field(default=None, repr=False)
    commercial_review_passwords: tuple[str,str] | None = field(default=None, repr=False)
    commercial_handover_passwords: tuple[str,str] | None = field(default=None, repr=False)
    commercial_epoch_read_key: str | None = field(default=None, repr=False)
    commercial_epoch_write_fixture: tuple[str,str,str] | None = field(default=None, repr=False)

    @property
    def forest_enabled(self) -> bool:
        return self.application_domain in {'forest', 'combined_lab'}

    @property
    def economy_enabled(self) -> bool:
        return self.application_domain in {'economy', 'combined_lab'}

    @property
    def managed(self) -> bool:
        return self.environment in {"staging", "production"}

    @property
    def requires_migrations(self) -> bool:
        return self.managed or self.integrated_lab


def flag(env: Mapping[str, str], key: str, default: bool) -> bool:
    raw = env.get(key, str(default)).lower()
    if raw not in {"true", "false"}:
        raise RuntimeError(f"Invalid boolean setting: {key}")
    return raw == "true"


def load_runtime(env: Mapping[str, str]) -> RuntimeConfig:
    mode = env.get("ARANYA_ENV", "development")
    if mode not in {"development", "test", "staging", "production"}:
        raise RuntimeError("Invalid ARANYA_ENV")
    managed = mode in {"staging", "production"}
    lab = flag(env, "ARANYA_INTEGRATED_LAB", False)
    url = env.get("DATABASE_URL", "" if managed or lab else "sqlite:///./aranya.db")
    try:
        parsed = make_url(url)
    except (ArgumentError, ValueError, TypeError):
        raise RuntimeError("Invalid DATABASE_URL") from None
    simulation = flag(env, "ARANYA_SIMULATION", mode != "production")
    create = flag(env, "ARANYA_ALLOW_CREATE_ALL", False)
    domain = env.get("ARANYA_APPLICATION_DOMAIN", "" if managed else "combined_lab")
    if domain not in {"forest", "economy", "combined_lab"}:
        raise RuntimeError("Explicit valid application domain required")
    if managed and domain == "forest":
        issuer=env.get("ARANYA_FOREST_IDENTITY_ISSUER", "")
        raw_keys=env.get("ARANYA_FOREST_IDENTITY_VERIFY_KEYS", "")
        def unique_pairs(pairs):
            result={}
            for key,value in pairs:
                if key in result:
                    raise ValueError("Duplicate managed verification key")
                result[key]=value
            return result
        try:
            parsed_issuer=urlsplit(issuer)
            _=parsed_issuer.port
            keys=json.loads(raw_keys,object_pairs_hook=unique_pairs)
            valid_issuer=(1<=len(issuer)<=512 and parsed_issuer.scheme=="https" and parsed_issuer.hostname
                and not parsed_issuer.username and not parsed_issuer.password
                and not parsed_issuer.query and not parsed_issuer.fragment
                and issuer.strip()==issuer and not any(c.isspace() for c in issuer)
                and parsed_issuer.hostname not in ("localhost","127.0.0.1","::1")
                and not parsed_issuer.hostname.endswith(".localhost")
                and not parsed_issuer.hostname.endswith("."))
            valid_keys=(len(raw_keys)<=512 and isinstance(keys,dict) and 1<=len(keys)<=2
                and all(isinstance(k,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",k) for k in keys)
                and all(isinstance(v,str) and re.fullmatch(r"[0-9a-f]{64}",v) for v in keys.values())
                and len(set(keys.values()))==len(keys))
            if not valid_issuer or not valid_keys:
                raise ValueError("Invalid trust snapshot")
        except (ValueError,TypeError,RecursionError):
            raise RuntimeError("Managed forest identity trust snapshot required") from None
    if domain == "combined_lab" and (managed or not simulation):
        raise RuntimeError("Combined application domain is synthetic laboratory only")
    if lab and domain != "combined_lab":
        raise RuntimeError("Integrated lab requires combined laboratory domain")
    if lab:
        if (mode != "test" or not simulation or create or parsed.drivername != "postgresql+psycopg"
                or parsed.host != "db" or parsed.database != "aranya_lab" or parsed.username != "aranya_lab"
                or not parsed.password or parsed.query or len(env.get("ARANYA_JWT_SECRET", "").encode()) < 32):
            raise RuntimeError("Integrated lab requires isolated test PostgreSQL and simulation")
    if managed:
        if parsed.drivername != "postgresql+psycopg" or not parsed.database or not parsed.host:
            raise RuntimeError("Managed runtime requires explicit PostgreSQL psycopg URL")
        # Closed libpq parameter vocabulary: no URL service, hostaddr, options
        # or alternate endpoint override. Explicit TLS and GSS choices prevent
        # opportunistic plaintext or GSS transport in the managed profile.
        q=parsed.query
        root=q.get("sslrootcert")
        if (not parsed.username or not parsed.password or parsed.host.startswith("/")
                or "," in parsed.host or set(q)!={"sslmode","sslrootcert","gssencmode","connect_timeout"}
                or q.get("sslmode")!="verify-full" or q.get("gssencmode")!="disable"
                or not isinstance(root,str) or not PurePosixPath(root).is_absolute()
                or ".." in PurePosixPath(root).parts
                or q.get("connect_timeout") not in ("3","5","10")):
            raise RuntimeError("Managed runtime requires explicit verified database TLS")
        if create:
            raise RuntimeError("Managed runtime forbids schema bootstrap")
        if len(env.get("ARANYA_JWT_SECRET", "").encode()) < 32:
            raise RuntimeError("Managed runtime requires a strong signing secret")
        origins = env.get("ARANYA_ALLOWED_ORIGINS", "").split(",")
        for origin in origins:
            try:
                p = urlsplit(origin.strip())
                valid = p.scheme == "https" and p.hostname and not p.username and not p.password and not p.path and not p.query and not p.fragment and "*" not in origin
            except ValueError:
                valid = False
            if not valid:
                raise RuntimeError("Managed runtime requires explicit HTTPS origins")
        if mode == "production" and simulation:
            raise RuntimeError("Production forbids simulation mode")
        if mode == "staging" and not simulation:
            raise RuntimeError("Staging must remain simulation-only")
    mediated = flag(env, "ARANYA_LAB_COMMERCIAL_MEDIATION", False)
    passwords = (env.get("ARANYA_LAB_COMMERCIAL_WRITER_A", ""), env.get("ARANYA_LAB_COMMERCIAL_WRITER_B", ""))
    if mediated:
        if not (lab and mode == "test" and simulation and domain == "combined_lab"):
            raise RuntimeError("Commercial mediation qualification requires isolated synthetic lab")
        if any(not re.fullmatch(r"[0-9a-f]{64}", value) for value in passwords) or passwords[0] == passwords[1]:
            raise RuntimeError("Distinct restricted writer credentials required")
    elif any(passwords):
        raise RuntimeError("Unexpected commercial mediation credentials")
    review_mediated=flag(env,"ARANYA_LAB_REVIEW_MEDIATION",False)
    review_passwords=(env.get("ARANYA_LAB_REVIEW_WRITER_B",""),env.get("ARANYA_LAB_REVIEW_WRITER_A",""))
    if review_mediated:
        if not (lab and mode=="test" and simulation and domain=="combined_lab"):
            raise RuntimeError("Review mediation requires isolated synthetic lab")
        if any(not re.fullmatch(r"[0-9a-f]{64}",v) for v in review_passwords) or len(set(review_passwords))!=2:
            raise RuntimeError("Distinct restricted reviewer credentials required")
        if mediated and set(passwords)&set(review_passwords):
            raise RuntimeError("Writer and reviewer credentials must be distinct")
    elif any(review_passwords):
        raise RuntimeError("Unexpected review mediation credentials")
    handover_mediated=flag(env,"ARANYA_LAB_HANDOVER_MEDIATION",False)
    handover_passwords=(env.get("ARANYA_LAB_HANDOVER_RECIPIENT",""),env.get("ARANYA_LAB_HANDOVER_FOREIGN",""))
    if handover_mediated:
        if not (lab and mode=="test" and simulation and domain=="combined_lab"):
            raise RuntimeError("Handover mediation requires isolated synthetic lab")
        if any(not re.fullmatch(r"[0-9a-f]{64}",v) for v in handover_passwords) or len(set(handover_passwords))!=2:
            raise RuntimeError("Distinct restricted handover credentials required")
        existing=(set(passwords) if mediated else set()) | (set(review_passwords) if review_mediated else set())
        if existing & set(handover_passwords):
            raise RuntimeError("Handover credentials must be separate")
    elif any(handover_passwords):
        raise RuntimeError("Unexpected handover mediation credentials")
    epoch_key=env.get("ARANYA_LAB_COMMERCIAL_EPOCH_READ_KEY")
    if epoch_key is not None:
        if not (lab and mode=="test" and simulation and domain=="combined_lab" and not create
                and not mediated and not review_mediated and not handover_mediated
                and not any("ARANYA_SYNTHETIC_"+name+"_VERIFY_KEY" in env for name in ("READ","DOSSIER"))):
            raise RuntimeError("Epoch read qualification requires isolated non-mediated lab")
        if not re.fullmatch(r"[0-9a-f]{64}",epoch_key):
            raise RuntimeError("Explicit epoch public verification key required")
    epoch_write=(env.get("ARANYA_LAB_EPOCH_WRITE_OPERATION"),env.get("ARANYA_LAB_EPOCH_WRITE_OBJECT"),env.get("ARANYA_LAB_EPOCH_WRITE_PASSWORD"))
    if any(value is not None for value in epoch_write):
        operation,object_id,password=epoch_write
        prefixes={"transition":"ART","review":"ARO","handover":"ARH"}
        if (epoch_key is None or operation not in prefixes or not object_id or not password
                or not re.fullmatch(prefixes[operation]+r"-[A-F0-9]{12}",object_id)
                or not re.fullmatch(r"[0-9a-f]{64}",password)):
            raise RuntimeError("Explicit single-object epoch write qualification required")
    else:
        epoch_write=None
    return RuntimeConfig(mode, url, simulation, create, lab, domain, passwords if mediated else None,
                         review_passwords if review_mediated else None,
                         handover_passwords if handover_mediated else None, epoch_key, epoch_write)


def require_release_authority(runtime: RuntimeConfig) -> None:
    """Current engineering release gate, not an environment-variable bypass.

    Integrated lab acceptance does not establish a production security profile,
    approved statutory authority or release approval. Remove this gate only via
    a reviewed change carrying the applicable independent acceptance evidence.
    """
    if runtime.environment == "production":
        raise RuntimeError("Production release HOLD: independent qualification required")
