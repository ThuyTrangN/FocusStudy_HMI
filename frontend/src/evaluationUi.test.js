import test from "node:test";import assert from "node:assert/strict";
import {evaluationSteps,surveyPayload,surveyErrors,emptyAnswers,sameAnswers} from "./evaluationUi.js";
test("B-first progress follows server survey completion, never label order",()=>{
 const e={order:"B_FIRST",consent:true,sessions:[{id:"b",condition:"B",status:"completed",surveyed:false}],next_condition:null,pair_complete:false,final_submitted:false};const s=evaluationSteps(e);assert.deepEqual(s.map(v=>v.label),["Chuẩn bị","Phiên B","Khảo sát B","Phiên A","Khảo sát A","SUS"]);assert.equal(s[1].done,true);assert.equal(s[2].done,false);assert.equal(s[3].available,false);assert.equal(s[5].available,false);
});
test("not enough experience stays null; v2 prompt scores clear for not-seen exposure",()=>{
 const b={questionnaire_version:"session-pilot-v2",answers:{annoyance:3,helpfulness:null,control:4,self_reported_focus:3},difficulty_steps:[],actual_experience:"  ",expected_experience:"Nội dung",prompt_exposure:"unsure",prompt_timeliness:4,prompt_clarity:5};const p=surveyPayload(b);assert.equal(p.answers.helpfulness,null);assert.equal(p.prompt_timeliness,null);assert.equal(p.prompt_clarity,null);assert.equal(p.actual_experience,null);assert.equal(p.difficulty_steps,null);assert.equal(b.prompt_clarity,5);assert.deepEqual(surveyErrors(p,false),{});assert.equal(surveyPayload({...b,answers:{...b.answers,helpfulness:1}}).answers.helpfulness,1);
});
test("legacy versions remain unchanged and lost-success comparison ignores object key order",()=>{
 const saved={questionnaire_version:"session-pilot-v1",answers:{annoyance:1,helpfulness:null,control:2,self_reported_focus:3}};assert.deepEqual(emptyAnswers(false,"session-pilot-v2",saved),saved);assert.equal("difficulty_steps" in surveyPayload(saved),false);assert.equal(sameAnswers({a:1,b:{c:null}},{b:{c:null},a:1}),true);assert.equal(sameAnswers({answers:{helpfulness:null}},{answers:{helpfulness:1}}),false);
});
