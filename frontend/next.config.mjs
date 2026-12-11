import { enforceBuildProfile } from "./scripts/build-profile.mjs";
/** @type {import('next').NextConfig} */
const nextConfig = (phase) => {
  if (phase === "phase-production-build") enforceBuildProfile(process.env);
  return { output: "standalone" };
};
export default nextConfig;
