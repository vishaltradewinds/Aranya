import type {ReactNode} from "react"
import BackendCapabilityGate from "../../components/backend-capability-gate"
export default function EconomyLayout({children}:{children:ReactNode}){
  return <BackendCapabilityGate feature="economy_workflows">{children}</BackendCapabilityGate>
}
