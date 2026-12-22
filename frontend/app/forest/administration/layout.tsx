import type {ReactNode} from "react"
import BackendCapabilityGate from "../../../components/backend-capability-gate"
export default function ForestAdministrationLayout({children}:{children:ReactNode}){
  return <BackendCapabilityGate feature="forest_identity_administration">{children}</BackendCapabilityGate>
}
