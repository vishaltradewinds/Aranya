import type {ReactNode} from "react"
import BackendCapabilityGate from "../../../components/backend-capability-gate"
export default function EconomyAdministrationLayout({children}:{children:ReactNode}){
  return <BackendCapabilityGate feature="economy_identity_administration">{children}</BackendCapabilityGate>
}
