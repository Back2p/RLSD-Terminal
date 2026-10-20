import fs from 'node:fs/promises';
import path from 'node:path';
import {Presentation, PresentationFile} from '@oai/artifact-tool';
import {finalizePresentation} from '/Users/yaowenjia/.codex/plugins/cache/openai-primary-runtime/presentations/26.1015.12040/skills/presentations/container_tools/artifact_tool_utils.mjs';
const root='/private/tmp/task100-weekly-ppt-20261020';
const out=path.join(root,'handoff/weekly_20261020');
const skill='/Users/yaowenjia/.codex/plugins/cache/openai-primary-runtime/presentations/26.1015.12040/skills/presentations';
const p=Presentation.create({slideSize:{width:1280,height:720}});
const C={red:'#800000',ink:'#1e293b',gray:'#475569',line:'#dee2e6',light:'#f8f9fa',pink:'#f8eeee'};
const font='PingFang SC';
function text(s,t,x,y,w,h,size=26,color=C.ink,bold=false){
 const a=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
 a.text=t; a.text.style={typeface:font,fontSize:size,color,bold}; return a;
}
function line(s,x,y,w,color=C.red,dashed=false){return s.shapes.add({geometry:'rect',position:{left:x,top:y,width:w,height:1.5},fill:color,line:{fill:color,width:0,style:dashed?'dashed':'solid'}});}
function base(title,num,foot){const s=p.slides.add();s.background.fill='#ffffff';text(s,'Terminal Agent / 本周实验进展 · 2026.10.20',64,24,1100,28,18,C.gray);text(s,title,64,72,1152,57,34,C.red,true);line(s,64,132,1152);text(s,foot,64,659,1100,42,17,C.gray);text(s,String(num),1190,669,35,27,18,C.gray);return s;}
function node(s,x,y,label,desc,best=false){s.shapes.add({geometry:'rect',position:{left:x,top:y,width:300,height:106},fill:best?C.pink:C.light,line:{fill:C.line,width:1}});line(s,x,y,300);text(s,label,x+20,y+15,265,36,28,C.red,true);text(s,desc,x+20,y+59,265,31,23,C.gray);}
function table(s,values,x,y,width,height,widths,highlight=-1){const t=s.tables.add({rows:values.length,columns:values[0].length,left:x,top:y,width,height,columnWidths:widths,values});t.borders.assign({fill:C.line,width:1,style:'solid'});t.cells.block({row:0,column:0,rowCount:values.length,columnCount:values[0].length}).assign({textStyle:{typeface:font,fontSize:24,color:C.ink},margins:{left:14,right:10,top:10,bottom:8}});for(let r=0;r<values.length;r++)for(let c=0;c<values[0].length;c++){const cell=t.getCell(r,c);cell.fill=r===0?'#eef0f2':r===highlight?C.pink:(r%2===0?C.light:'#ffffff');cell.text.style={typeface:font,fontSize:24,color:r===highlight?C.red:C.ink,bold:r===0||r===highlight};}return t;}
const notes=[
`这周我们想回答两个问题：成功轨迹做监督微调，也就是 SFT，能不能提高 Terminal 任务成功率？接着用 GRPO 强化学习，是否还能改善？我们从同一份 M0 出发。注意，M0 已经过此前的 merged-SFT，并不是原始 Qwen3。主线是先用24条成功轨迹、135个动作样本做17次SFT更新，得到M2，再做5次GRPO、80条训练轨迹，得到M3。我们还做了直接GRPO20次、在M3上追加低学习率GRPO，以及从M2开始的Hindsight对照。所有结果用同一个冻结DEV40比较：10个任务，每题4个槽位。它是反复观察的任务池内评估，不是独立泛化测试。`,
`结果表里，M0是50%，单独追加SFT的M2降到22.5%；接着做5次GRPO的M3达到60%，是本轮最高分。直接从M0做20次GRPO只有37.5%，在M3上再做5次低学习率更新是42.5%，Hindsight-only为20%。所以我们观察到，更多训练和更复杂的信用分配，并没有自动带来更高分。这里不能说已经证明SFT加GRPO优于直接GRPO：两组的初始化和更新预算不一样。Task98扩大了SFT数据，虽然SFT完成，但后续链路中断，没有DEV分数。未评估不是零分，也不能说扩展数据无效。`,
`配对看，M3相对M0新增8个成功槽、丢失4个，净增加4个，也就是10个百分点。相对M2，M3新增15个、没有丢失。Task89虽比M3总分低，却有5个独有成功槽，同时丢失12个，说明更新后任务覆盖也会改变。四个槽位来自同一个任务，不能把它们当成40个独立任务。下一步不在这批已观察DEV上继续追分。扩展数据已经有48条认证轨迹和265个动作样本；周会后先解决阶段环境隔离，再用同初始化、同GRPO预算的对照，以及独立任务和多次训练种子，区分SFT和GRPO的贡献。目前能报告的最好观察结果仍是M3的60%，不是算法或泛化能力的最终结论。`
];
const sources='来源：统计基线 commit 0491576503d16cf1c929a5d9245fc7c4d0cf6ea5；handoff/weekly_20261020/WEEKLY_PAIRED_SLOTS.csv。Task86 Issue1；Task88 edf8d5f；Task89 cb5f2227；Task96 3ce5b716；Task98 b875e846。完整链接见同目录 WEEKLY_EVIDENCE_INDEX.md。模板：https://masaki39.net/marp-mcp/example-default-academic-style.html';
let s=base('本周比较了 SFT、GRPO 与 Hindsight 的训练路线',1,'统一评估：10 个任务 × 4 个固定槽位；训练轨迹数不等于 DEV 成功率。');
text(s,'主线：成功轨迹监督学习 → 强化学习',64,158,1100,38,27,C.ink,true);
node(s,64,220,'M0 · 20/40','已有 SFT 初始化');
node(s,490,220,'M2 · 9/40','成功轨迹 SFT');
node(s,916,220,'M3 · 24/40','GRPO：5U / 80 条',true);
text(s,'SFT 17U',368,224,116,29,22,C.gray);text(s,'→',397,263,65,45,38,C.red);
text(s,'GRPO 5U',792,224,122,29,22,C.gray);text(s,'→',822,263,65,45,38,C.red);
for(const x of [197,623,1049])text(s,'↓',x,340,60,42,34,C.red);
node(s,64,397,'Task88 · GRPO','20U / 320 条轨迹');
node(s,490,397,'Task96 · H-only','5U / 80 条轨迹');
node(s,916,397,'Task89 · GRPO','低 LR：5U / 80 条');
s.shapes.add({geometry:'rect',position:{left:64,top:546,width:1152,height:71},fill:'none',line:{fill:'#94a3b8',width:1,style:'dashed'}});
text(s,'Task98（未评估）：M0 → 扩展 SFT → Merge → GRPO → DEV40',84,563,1110,36,25,C.gray);
s.speakerNotes.text=notes[0]+'\n\nU=optimizer update；GRPO新鲜训练轨迹数量为每update16条。Task89 LR=3e-7。\n'+sources;
s=base('M3 最高为 24/40，增加训练量未必更好',2,'同一反复观察的任务池内 DEV40；不同路线预算不匹配，不能据此证明 SFT 的因果增益。');
table(s,[['模型 / 实验','起点与本轮训练','DEV40','相对 M0'],['M0','已有 merged-SFT 初始化','20/40 · 50%','—'],['M2','M0 → SFT 17U','9/40 · 22.5%','−27.5 pp'],['M3','M2 → GRPO 5U','24/40 · 60%','+10 pp'],['Task88','M0 → GRPO 20U','15/40 · 37.5%','−12.5 pp'],['Task89','M3 → GRPO 5U，LR=3e-7','17/40 · 42.5%','−7.5 pp'],['Task96','M2 → Hindsight 5U','8/40 · 20%','−30 pp'],['Task98','扩展 SFT 数据链；GRPO 未完成','未评估（—）','—']],64,163,1152,450,[180,462,300,210],3);
s.speakerNotes.text=notes[1]+'\n\npp=百分点。Task96有效Hindsight配置；不使用Task95无效方法运行。Task98 Attempt-02/03分别SFT34/34，仅02完成merge；GRPO和DEV均无。\n'+sources;
s=base('M3 净增 4 个成功槽，仍需独立对照验证',3,'配对统计仅描述这 40 个槽位；同一任务的四个槽位相关，不是 40 个独立任务。');
table(s,[['比较（后者为参照）','新增成功','丢失成功','净变化'],['M3 vs M0','8','4','+4（+10 pp）'],['M3 vs M2','15','0','+15'],['Task89 vs M3','5','12','−7（−17.5 pp）']],64,166,1152,224,[420,220,220,292],1);
text(s,'扩展数据：已准备好，但尚无新的效果结论',64,425,1152,39,27,C.red,true);
text(s,'48 条认证轨迹 / 265 个动作样本；SFT 已完成，GRPO / DEV 未完成。',64,472,1152,44,26);
text(s,'下一步：先接通阶段环境隔离，再做预算匹配的独立对照',64,545,1152,40,27,C.red,true);
text(s,'同初始化、同 GRPO 预算；独立任务池与多训练种子，区分各环节贡献。',64,591,1152,40,25);
s.speakerNotes.text=notes[2]+'\n\n完整四格：M3/M0 both16,M3only8,M0only4,neither12；M3/Task89 both12,M3only12,Task89only5,neither11。Task98两次SFT34/34不构成两次完整实验；仅Attempt02完成merge。所有下一步均待新授权，本制作任务无任何模型调用。\n'+sources;
for(let i=0;i<3;i++){const b=await p.export({slide:p.slides.items[i],format:'png',scale:1.5});await fs.writeFile(path.join(out,`slide_previews/slide-${i+1}.png`),new Uint8Array(await b.arrayBuffer()));}
await fs.mkdir(path.join(root,'.codex-finalizer'),{recursive:true});
await (await PresentationFile.exportPptx(p)).save(path.join(root,'.codex-finalizer/candidate.pptx'));
const result=await finalizePresentation({workspaceDir:root,candidatePath:path.join(root,'.codex-finalizer/candidate.pptx'),finalPath:path.join(out,'WEEKLY_REPORT_3MIN.pptx'),pythonExecutable:'/Users/yaowenjia/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3',integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit','--require-native-table-slide','2','--require-native-table-slide','3'],explicitTotalSlideCount:3,requiredNativeTableOwnerSlides:[2,3],fontPolicy:{basis:'design',families:[font]},verifyArtifactToolImport:true,receiptPath:path.join(root,'.codex-finalizer/validation.json')});
console.log(JSON.stringify(result));
await fs.writeFile(path.join(out,'WEEKLY_ORAL_SCRIPT_3MIN.md'),'# 周会逐页讲稿（约3分钟）\n\n'+notes.map((n,i)=>`## 第${i+1}页（约60秒）\n\n${n}`).join('\n\n')+'\n\n## 备答：种子与配对口径\n\n冻结 manifest 的 eval_seed=311、313，每个seed有slot 0、1；temperature=0。训练配置中的seed17不能代替评估槽位seed。PPT不将本轮称为40次单seed测试，也不声称独立多训练seed复现。Task89与M3完整配对为both12、M3-only12、Task89-only5、neither11。\n');
