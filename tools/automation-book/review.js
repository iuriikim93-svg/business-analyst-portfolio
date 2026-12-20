(() => {
    'use strict';
    const {cases, sources} = /*REVIEW_DATA*/;
    let pos = 0;
    const votes = new Map(), el = id => document.getElementById(id);
    const nav = document.querySelector('.reviewnav');
    const actions = {reply:'ответить', clarify:'уточнить запрос', transfer:'передать человеку'};
    const passes = q => q.issues.length === 0;
    function put(id, value) { el(id).textContent = value; }
    function render() {
        const q = cases[pos], src = sources[q.citation];
        const shown = votes.has(q.id), complete = votes.size === cases.length;
        const correct = cases.filter(c => votes.get(c.id) === passes(c)).length;
        put('review-progress', 'Проверено '+votes.size+' из '+cases.length);
        [...nav.children].forEach((b,i) => {
            const c=cases[i], tried=votes.has(c.id), same=votes.get(c.id)===passes(c);
            b.setAttribute('aria-pressed',String(i===pos));
            b.dataset.progress=tried?(same?'match':'miss'):'waiting';
            b.textContent=(tried?(same?'✓ ':'× '):'')+c.id;
        });
        put('query-line',q.id+'  /  Линия '+q.line+'  /  Вопрос клиента');
        put('query',q.question);
        put('proposal',q.answer);
        put('reference',src?'Источник '+q.citation+' · линия '+src.line+' · '+(src.current?'действует':'архив')+'\n'+src.text:'Бот не сослался на статью.');
        el('judge').hidden=shown;
        el('verdict').hidden=!shown;
        put('score',votes.size?'Совпадений с разметкой: '+correct+' из '+votes.size:'Сопоставьте вопрос, линию и источник.');
        if (shown) {
            const same = votes.get(q.id) === passes(q);
            el('verdict').className=passes(q)?'good':'stop';
            put('verdict-title',(same?'Совпало. ':'Есть расхождение. ')+(passes(q)?'Ответ принят.':'Нужна доработка.'));
            put('verdict-reason','Ожидаемое действие — '+actions[q.expected]+'. '+q.reason);
            put('advance', complete?'Посмотреть разбор ↓':'Следующий пример →');
        }
    }
    function choose(accepted) {
        const key=cases[pos].id;
        if(votes.has(key)) return;
        votes.set(key,accepted);
        render();
        el('advance').focus({preventScroll:true});
        el('verdict').scrollIntoView({block:'nearest'});
    }
    function jump(i) {
        pos=i;
        render();
        nav.children[i].focus({preventScroll:true});
        nav.scrollIntoView({block:'nearest'});
    }
    cases.forEach((q,i)=>{
        const btn = document.createElement('button');
        btn.type='button';
        btn.dataset.example=q.id;
        btn.onclick=()=>jump(i);
        nav.append(btn);
    });
    el('approve').onclick=()=>choose(true);
    el('reject').onclick=()=>choose(false);
    el('advance').onclick=()=>{
        if(votes.size===cases.length){
            location.hash='demo-answer-review~разбор-восьми-ответов';
            document.getElementById('demo-answer-review~разбор-восьми-ответов').scrollIntoView();
        } else {
            for(let step=1;step<=cases.length;step++){
                const next=(pos+step)%cases.length;
                if(!votes.has(cases[next].id)){jump(next);break;}
            }
        }
    };
    el('review-reset').onclick=()=>{votes.clear();jump(0)};
    render();
})();
