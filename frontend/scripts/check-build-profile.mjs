import { enforceBuildProfile } from "./build-profile.mjs";
try {
  const profile = enforceBuildProfile(process.env);
  console.log("Frontend build profile:", profile.profile, profile.domain, "synthetic only");
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
