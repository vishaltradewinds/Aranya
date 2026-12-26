"use client"
import {useEffect,useState,type ReactNode} from "react"
import {getCapabilities,type AranyaCapabilities,type FeatureCapability,unavailableReason} from "../lib/aranya-api"

type FeatureKey=keyof AranyaCapabilities["features"]
export default function BackendCapabilityGate({feature,children}:{feature:FeatureKey;children:ReactNode}){
  const [state,setState]=useState<{loading:boolean;capability:FeatureCapability|null;error:boolean}>({loading:true,capability:null,error:false})
  useEffect(()=>{
    const controller=new AbortController()
    getCapabilities(controller.signal).then(value=>{
      if(!controller.signal.aborted)setState({loading:false,capability:value.features[feature],error:false})
    }).catch(()=>{
      if(!controller.signal.aborted)setState({loading:false,capability:null,error:true})
    })
    return ()=>controller.abort()
  },[feature])
  if(state.loading)return <section className="walk-panel" role="status">Checking backend capability…</section>
  if(state.error||!state.capability?.available)return <section className="walk-panel" role="status" aria-live="polite">
    <h1>Backend capability unavailable</h1>
    <p>{state.error?"The ARANYA capability service could not be reached. No protected API request was attempted.":unavailableReason(state.capability??undefined)}</p>
    <p>Access is not inferred from frontend flags or page visibility. Production release remains on HOLD.</p>
  </section>
  return <>{children}</>
}
