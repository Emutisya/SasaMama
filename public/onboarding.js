function createExperience({post,onStart,onUpdate}) {
  const q=selector=>document.querySelector(selector), fields=q('#setup-fields');
  let step=0, draft=fresh(), setup=null;
  function fresh(){return {journey:'',age:'',supporter_role:'other',date_method:'',date:''};}
  function element(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text)n.textContent=text;return n;}
  function steps(){const result=['journey'];if(['pregnant','trying'].includes(draft.journey))result.push('about');if(['pregnant','supporting'].includes(draft.journey)){result.push('method');if(draft.date_method&&draft.date_method!=='unknown')result.push('date');}return result;}
  function today(){const parts=new Intl.DateTimeFormat('en-GB',{timeZone:'Africa/Nairobi',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());return ['year','month','day'].map(type=>parts.find(p=>p.type===type).value).join('-');}
  function shift(value,days){const d=new Date(value+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);}
  function error(message){q('#setup-error').textContent=message;q('#setup-error').hidden=!message;}
  function choice(key,value,title,description=''){
    const b=element('button','choice');b.type='button';b.dataset.value=value;b.setAttribute('aria-pressed',String(draft[key]===value));
    const text=element('span','choice-text');text.append(element('span','choice-title',title));if(description)text.append(element('span','choice-description',description));b.append(text,element('span','choice-radio'));
    b.onclick=()=>{draft[key]=value;if(key==='journey'){draft.date='';draft.date_method='';}render(false);};return b;
  }
  function textField(labelText,type,value,onInput,hint=''){
    const label=element('label','setup-label',labelText),input=element('input','setup-input');input.type=type;input.value=value;input.autocomplete='off';
    if(type==='text'){input.maxLength=32;input.placeholder='A nickname is lovely';}else{input.min='1';input.max='120';input.step='1';input.inputMode='numeric';input.placeholder='For example, 28';}
    input.oninput=()=>{onInput(input.value);error('');};label.append(input);fields.append(label);if(hint)fields.append(element('p','field-hint',hint));return input;
  }
  function render(focus=true){
    const path=steps(),kind=path[step];fields.replaceChildren();error('');
    q('#setup-back').disabled=step===0;q('#setup-next').disabled=(kind==='journey'&&!draft.journey)||(kind==='method'&&!draft.date_method);
    q('#setup-next').textContent=step===path.length-1?'Continue':'Next';
    const progress=q('#setup-progress');progress.replaceChildren();progress.setAttribute('aria-label','Step '+(step+1)+' of '+path.length);
    for(let i=0;i<path.length;i++){const dot=element('span',i===step?'step-dot current':'step-dot'+(i<step?' complete':''));if(i===step)dot.setAttribute('aria-current','step');progress.append(dot);}
    const heading=q('#setup-title'),description=q('#setup-description');
    if(kind==='journey'){
      heading.textContent='What brings you to SasaMama?';description.textContent='SasaMama is your AI companion for pregnancy and antenatal care, offering source-linked information and help finding nearby care. Tell me where you are in your journey so I can tailor our conversation.';
      const options=element('div','choices');options.setAttribute('role','group');options.setAttribute('aria-labelledby','setup-title');
      options.append(choice('journey','pregnant',"I'm currently pregnant",'Learn about antenatal visits, pregnancy health and preparing for birth.'),choice('journey','trying',"I'm planning a pregnancy",'Understand preconception health and how to prepare for a healthy pregnancy.'),choice('journey','supporting',"I'm supporting an expectant mother",'Learn how to support someone through pregnancy and antenatal care.'),choice('journey','curious','I want to learn about antenatal care','Explore pregnancy health, ANC visits, tests and recommended care.'));fields.append(options);
      if(draft.journey==='supporting'){
        fields.append(element('p','relationship-label','I\u2019m her\u2026 (optional)'));const roles=element('div','relationship-options');
        for(const [value,title] of [['friend','Friend'],['partner','Partner'],['family','Family'],['other','Other supporter']]){const b=element('button','relationship-chip',title);b.type='button';b.setAttribute('aria-pressed',String(draft.supporter_role===value));b.onclick=()=>{draft.supporter_role=value;render(false);};roles.append(b);}fields.append(roles);
      }
    }else if(kind==='about'){
      heading.textContent='How old are you?';description.textContent='Only if you\u2019re comfortable sharing. A little context can help me explain things in a way that fits you, without asking for your birthday.';
      textField('Your age in years (optional)','number',draft.age,v=>draft.age=v,'Only an age group is used for conversation context, never to assess medical risk. Leave this blank to skip.');
    }else if(kind==='method'){
      heading.textContent='Do you have an approximate due date?';description.textContent='It can help me share information that fits the stage of pregnancy. It\u2019s completely fine not to know yet.';
      fields.append(choice('date_method','due_date','I have an approximate due date','For example, a date discussed with a midwife.'),choice('date_method','lmp','Use the last period to estimate','The first day of the last menstrual period (LMP).'),choice('date_method','unknown','I\u2019m not sure yet','Let\u2019s chat without a date.'));
      q('#setup-next').textContent=draft.date_method==='unknown'?'Continue':'Next';
    }else{
      const lmp=draft.date_method==='lmp';heading.textContent=lmp?'When did the last period start?':'What\u2019s the approximate due date?';
      description.textContent=lmp?'Use the first day of the last menstrual period, not the day it ended. This estimate assumes a 28-day cycle.':'This is an estimate, not a prediction of the day the baby will arrive. A midwife or scan can help confirm pregnancy dating.';
      const label=element('label','setup-label',lmp?'First day of the last menstrual period':'Approximate due date'),input=element('input','setup-input');input.type='date';input.required=true;input.min=shift(today(),lmp?-294:-14);input.max=shift(today(),lmp?0:280);input.value=draft.date;label.append(input);fields.append(label);
      const preview=element('p','date-preview');preview.setAttribute('aria-live','polite');fields.append(preview);
      function update(){draft.date=input.value;error('');preview.textContent=lmp&&input.validity.valid&&input.value?'Approximate due date: '+new Date(shift(input.value,280)+'T12:00:00Z').toLocaleDateString('en-GB',{day:'numeric',month:'long',year:'numeric'})+'. This does not confirm pregnancy.':'';}
      input.oninput=update;update();
      fields.append(element('p','field-hint',lmp?'Unsure of the date, or cycles not usually 28 days? Go back and choose \u201cI\u2019m not sure yet\u201d. A health worker can help with dating.':'You can go back and choose \u201cI\u2019m not sure yet\u201d at any time.'));
      const source=element('a','estimate-source','How date estimates work');source.href='https://www.nhs.uk/pregnancy/finding-out/due-date-calculator/';source.target='_blank';source.rel='noopener noreferrer';fields.append(source);
    }
    if(focus)heading.focus({preventScroll:true});
  }
  function show(){q('#startup').hidden=true;q('#chat-view').hidden=true;q('#onboarding').hidden=false;render();}
  function notice(){q('#notice-agree').checked=false;q('#notice-continue').disabled=true;q('#notice-error').hidden=true;q('#welcome-notice').showModal();}
  q('#setup-form').onsubmit=e=>{e.preventDefault();if(!q('#setup-form').reportValidity())return;if(q('#setup-next').disabled)return;if(step<steps().length-1){step++;render();}else notice();};
  q('#setup-back').onclick=()=>{if(step>0){step--;render();}};
  q('#skip-setup').onclick=()=>{draft=fresh();draft.journey='unknown';step=0;notice();};
  q('#notice-close').onclick=()=>{q('#welcome-notice').close();render();};
  q('#notice-agree').onchange=e=>q('#notice-continue').disabled=!e.target.checked;
  q('#notice-restart').onclick=()=>q('#new-chat').click();
  q('#notice-continue').onclick=async()=>{
    if(!q('#notice-agree').checked)return;
    const buttons=q('#welcome-notice').querySelectorAll('button');buttons.forEach(b=>b.disabled=true);q('#notice-error').hidden=true;
    try{
      const body={journey:draft.journey||'unknown',date_method:draft.date_method||'unknown',supporter_role:draft.supporter_role};
      if(draft.age!=='')body.age=Number(draft.age);if(draft.date)body.date=draft.date;
      const data=await post('/api/profile',body);setup=data.setup;draft=fresh();q('#setup-fields').replaceChildren();q('#welcome-notice').close();onStart(setup);
    }catch(e){q('#notice-error').textContent=e.message;q('#notice-error').hidden=false;}
    finally{buttons.forEach(b=>b.disabled=false);q('#notice-continue').disabled=!q('#notice-agree').checked;}
  };
  return {
    show,
    restore(saved){setup=saved;onStart(saved);},
    update(saved){setup=saved;onUpdate(saved);},
    reset(){if(q('#welcome-notice').open)q('#welcome-notice').close();step=0;draft=fresh();setup=null;show();}
  };
}
