import test from "node:test";
import assert from "node:assert/strict";
import { validSpatial } from "../app/forest/spatial-validation.ts";

const snapshot=(overrides={})=>({
  unit_id:"beat-01",grid:"ARANYA-SYNTHETIC-LOCAL-GRID/1",
  bounds:{xmin:0,ymin:0,xmax:100,ymax:100},
  items:[{id:"set-a",label:"Synthetic set A",x:0,y:100},{id:"set-b",label:"Synthetic set B",x:100,y:0}],
  has_more:false,simulated:true,geographic_location_verified:false,
  physical_activation_authorized:false,...overrides
});

test("accepts explicitly synthetic snapshot and inclusive envelope edges",()=>{
  assert.equal(validSpatial(snapshot(),"beat-01"),true);
});
test("rejects wrong unit and non-synthetic or authority-escalating flags",()=>{
  assert.equal(validSpatial(snapshot(),"range-01"),false);
  for(const patch of [{simulated:false},{geographic_location_verified:true},{physical_activation_authorized:true},{grid:"EPSG:4326"}])
    assert.equal(validSpatial(snapshot(patch),"beat-01"),false);
});
test("rejects absent or malformed bounds",()=>{
  for(const bounds of [null,{}, {xmin:0,ymin:0,xmax:0,ymax:1}, {xmin:-1,ymin:0,xmax:1,ymax:1},
    {xmin:0,ymin:0,xmax:1000001,ymax:1},{xmin:0.5,ymin:0,xmax:1,ymax:1}])
    assert.equal(validSpatial(snapshot({bounds}),"beat-01"),false);
});
test("rejects malformed, non-integer and out-of-envelope points",()=>{
  for(const point of [null,{}, {id:"x",label:"x",x:1.5,y:1},{id:"x",label:"x",x:-1,y:1},
    {id:"x",label:"x",x:1,y:101},{id:1,label:"x",x:1,y:1},{id:"x",label:1,x:1,y:1}])
    assert.equal(validSpatial(snapshot({items:[point]}),"beat-01"),false);
});
test("rejects non-array and oversized snapshots",()=>{
  assert.equal(validSpatial(snapshot({items:null}),"beat-01"),false);
  assert.equal(validSpatial(snapshot({items:Array.from({length:101},(_,i)=>({id:String(i),label:"x",x:1,y:1}))}),"beat-01"),false);
});
test("accepts empty snapshot without interpreting it as absence of equipment",()=>{
  assert.equal(validSpatial(snapshot({items:[]}),"beat-01"),true);
});
