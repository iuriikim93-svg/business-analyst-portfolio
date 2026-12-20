(() => {
    'use strict';
    const rows = /*DATA*/;
    let line = 'AB', selection = 'D06', fixed = false;
    const find = id => document.getElementById(id);
    const labels = {
        missing: 'Нет назначения', duplicate: 'Два назначения', wrong: 'Чужая очередь',
        silent: 'Нет уведомления', waiting: 'Нет приёма',
        accepted: 'Передача принята', reply: 'Без перевода'
    };
    const cause = {
        missing: 'Запрос на передачу есть. Получателя в журнале нет. Вернуть вопрос дежурному для назначения.',
        duplicate: 'В одной попытке два назначения. Клиенту помогли, но правила конфликтуют. Проверить порядок событий и защиту от повторов.',
        wrong: 'Сигнал и приём зафиксированы в другой линии. Проверить привязку бренда до показа контекста и выдачи ответа.',
        silent: 'Сотрудник назначен, но сигнал не зарегистрирован. Проверить оповещение и получить подтверждение от дежурного.',
        waiting: 'Сигнал есть, окно наблюдения истекло. Приём не подтверждён. Нужен ручной контроль очереди.',
        accepted: 'Есть одно назначение в нужной линии, сигнал и подтверждённый приём. Исход консультации проверяется отдельно.',
        reply: 'Перевода не было. Только подтверждение клиента даёт основание включить диалог в показатель подтверждённой помощи.'
    };
    const route = {reply:'ответ бота', rule:'передача по правилу', request:'попросил клиент', unknown:'бот не знает ответа'};
    const feedback = {yes:'Помощь подтверждена',no:'Клиенту не помогло',unknown:'Результат неизвестен'};
    const marker = s => s === 'reply' ? '●' : s === 'accepted' ? '✓' : '!';
    const rowClass = s => s === 'reply' ? 'reply' : s === 'accepted' ? 'accepted' : 'warn';
    function simulate(x) {
        if (!fixed || ['reply','accepted'].includes(x.status)) return x;
        return {...x,assigned_line:x.line,assignments:'1',notice:'1',accepted:'1',status:'accepted',corrected:true};
    }
    function render() {
        const part = rows.filter(r=>line.includes(r.line)).map(simulate);
        if (!part.some(d=>d.ticket === selection)) selection=(part.find(d=>rowClass(d.status)==='warn') || part[0]).ticket;
        const row = part.find(d=>d.ticket===selection);
        const count = key => part.filter(key).length;
        const total = part.length, auto = count(r=>r.route==='reply'), rules = count(r=>r.route==='rule');
        const ok = count(r=>r.status==='accepted'), yes=count(r=>r.route==='reply' && r.outcome==='yes');
        const sent=total-auto, bad=sent-ok;
        find('scores').innerHTML = [['В графе закрытий',auto+rules,total],['Без перевода',auto,total],
            ['Принято без сбоя',ok,sent],['Подтвердили помощь бота',yes,auto]]
            .map(([label,num,den])=>'<div><small>'+label+'</small><b>'+num+' / '+den+'</b><span>'+ (100*num/den).toLocaleString('ru-RU',{maximumFractionDigits:1})+'%</span></div>').join('');
        document.querySelectorAll('[data-line]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.line===line)));
        find('fix').textContent=fixed?'Вернуть исходные данные':'Исправить передачи';
        find('fix').setAttribute('aria-pressed',String(fixed));
        const cellBox=find('cells');
        cellBox.replaceChildren();
        for(const x of part) {
            const b=document.createElement('button');
            b.className=rowClass(x.status); b.dataset.ticket=x.ticket;
            b.textContent=marker(x.status)+' '+x.ticket;
            b.setAttribute('aria-pressed',String(x.ticket===selection));
            b.setAttribute('aria-label',x.ticket+' · '+labels[x.status]+' · '+x.topic);
            b.onclick=()=>{selection=x.ticket;render();cellBox.querySelector('[aria-pressed=true]').focus({preventScroll:true})};
            cellBox.append(b);
        }
        find('caseName').textContent=selection+' · '+row.topic;
        find('caseRoute').textContent='Линия '+row.line+' · '+route[row.route]+' · '+feedback[row.outcome];
        const states=row.route==='reply'?[['Бот ответил',true],['Перевода нет',true],['Помощь подтверждена',row.outcome==='yes']]:
          [['Очередь '+(row.assigned_line||'—'),row.line===row.assigned_line],
            ['Назначений '+row.assignments,row.assignments==='1'],
            [row.notice==='1'?'Сигнал есть':'Нет сигнала',row.notice==='1'],
            [row.accepted==='1'?'Приём есть':'Нет приёма',row.accepted==='1']];
        find('steps').innerHTML=states.map(([s,ok])=>'<span class="'+(ok?'accepted':'warn')+'">'+(ok?'✓ ':'· ')+s+'</span>').join('');
        find('cause').textContent=cause[row.status];
        find('nextcheck').textContent=row.corrected?'Учебный повтор. До исправления — '+labels[rows.find(x=>x.ticket===selection).status].toLowerCase()+'. Сведения об ответе клиента сохранены.':row.route==='rule'?'Входит и в графу закрытий, и в число запросов передачи.':row.route==='reply'?'Входит в графу закрытий.':'Не входит в графу закрытий.';
        find('explain').textContent= (fixed?'Смоделировали успешный приём. Исходный журнал не менялся. ':'Требуют проверки '+bad+' из '+sent+' передач. ')+'В графе закрытий '+(auto+rules)+' из '+total+'. Из них передано по правилу — '+rules+'.';
    }
    document.querySelectorAll('[data-line]').forEach(b=>b.onclick=()=>{line=b.dataset.line;render()});
    find('fix').onclick=()=>{fixed=!fixed;render()};
    render();
})();
