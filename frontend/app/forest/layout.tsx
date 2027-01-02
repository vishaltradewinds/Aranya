import type {ReactNode} from "react"
import BackendCapabilityGate from "../../components/backend-capability-gate"
export default function ForestLayout({children}:{children:ReactNode}){
  return <BackendCapabilityGate feature="forest_context">{children}</BackendCapabilityGate>
}
