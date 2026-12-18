"use strict";
(()=>{
  const root=MatchAttackView.create(AttackReport);
  const f=AttackReport.totals.first;
  document.getElementById("totals").textContent="首秒 30 秒窗共 "+f.chapters+" 道原题，"+
    f.crossings+" 题确认交汇。"+f.receipts+" 笔本人回执共 "+f.raw+" 金，其中 "+f.wave_linked+
    " 笔能接回拉野，"+f.attack_linked+" 笔能证明具体哪一发致死。缺少攻击记录时，尾刀归属保持未知。相邻秒与改题另列。";
  document.getElementById("reader").replaceChildren(root);
  document.getElementById("failure").hidden=true;
  document.getElementById("limits").hidden=false;
})();
