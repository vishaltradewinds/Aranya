// Build-time contract only. Authorization remains in the backend.
const loopback = new Set(["localhost", "127.0.0.1", "[::1]"]);
const domains = new Set(["forest", "economy"]);

function fail(message) {
  throw new Error(message);
}

export function inspectBuildProfile(env) {
  const profile = env.ARANYA_WEB_PROFILE;
  if (!["lab", "staging", "production"].includes(profile))
    fail("Explicit ARANYA_WEB_PROFILE required");
  const credential = env.NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB ?? "false";
  if (!["true", "false"].includes(credential))
    fail("Invalid credential lab flag");
  const domain = env.ARANYA_WEB_DOMAIN ?? (profile === "lab" ? "combined_lab" : "");
  const raw = env.NEXT_PUBLIC_ARANYA_API_URL ?? (profile === "lab" ? "http://localhost:8000" : "");
  let url;
  try { url = new URL(raw); } catch { fail("Explicit valid API origin required"); }
  if (raw.trim() !== raw || !/^https?:\/\//.test(raw) || /[?#\\]/.test(raw) ||
      url.username || url.password || url.pathname !== "/" || !url.hostname)
    fail("API must be a bare origin");
  if (profile === "lab") {
    if (domain !== "combined_lab") fail("Laboratory domain must be combined_lab");
    if (!(url.protocol === "https:" || (url.protocol === "http:" && loopback.has(url.hostname))))
      fail("Laboratory API must use HTTPS or loopback");
  } else {
    if (!domains.has(domain)) fail("Managed build requires explicit single domain");
    if (credential !== "false") fail("Managed build forbids credential lab");
    if (url.protocol !== "https:" || loopback.has(url.hostname) ||
        url.hostname.endsWith(".localhost") || url.hostname.endsWith("."))
      fail("Managed build requires explicit non-loopback HTTPS API origin");
  }
  return Object.freeze({profile,domain,apiOrigin:url.origin,credentialLab:credential==="true",
    syntheticOnly:profile==="lab" || profile==="staging",productionAuthorized:false,
    buildAuthorized:profile==="lab"});
}

export function enforceBuildProfile(env) {
  const result = inspectBuildProfile(env);
  if (!result.buildAuthorized)
    fail("Managed frontend build HOLD: independent domain and identity qualification required");
  return result;
}
