"""Jurisdiction-scoped, non-persistent ASU design preview."""
from hashlib import sha256
import json
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy import text
from .auth import Principal,current_forest_principal
from .forest_rbac import role_permits
from .deployment_dossier import _AUTH
from .hierarchy_bom import SiteDesign,site_design

def make_site_design_router(engine, *, simulation: bool):
    router=APIRouter(prefix='/api/v1/forest/units/{unit_id}/site-design',tags=['synthetic-site-design'])

    @router.post('')
    def preview(payload: SiteDesign,response: Response,
                unit_id: str=Path(min_length=1,max_length=40),
                principal: Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        # Same authority as preparation of a synthetic deployment dossier.
        # Calculation is not a mutation or a grant of statutory authority.
        if not simulation or not role_permits(principal.role,'dossier:submit'):
            raise HTTPException(403,'Site planning not permitted')
        params=dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=principal.role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite':
                c.exec_driver_sql('BEGIN')
                lock=''
            elif c.dialect.name=='postgresql':
                lock=' FOR SHARE OF d,g,f,o,u'
            else:
                raise HTTPException(503,'Unsupported database')
            if not c.execute(text(_AUTH+lock),params).first():
                raise HTTPException(404,'Site planning context not found')
            result=site_design(payload)
            canonical=json.dumps({'organization_id':params['org'],'unit_id':unit_id,
                'actor_id':params['actor'],'input':payload.model_dump(mode='json')},
                sort_keys=True,separators=(',',':'),ensure_ascii=True)
            return {**result,'unit_id':unit_id,'input_sha256':sha256(canonical.encode('ascii')).hexdigest(),
                    'simulated':True,'persisted':False}
    return router
