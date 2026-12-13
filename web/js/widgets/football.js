/* Football: live scores, fixtures, a team's card and league tables, from ESPN through the Mac. ES5 only. */
(function () {
  'use strict';

  var LEAGUES = [
    { value: 'esp.1', label: 'LaLiga' },
    { value: 'esp.2', label: 'LaLiga Hypermotion' },
    { value: 'eng.1', label: 'Premier League' },
    { value: 'ger.1', label: 'Bundesliga' },
    { value: 'ita.1', label: 'Serie A' },
    { value: 'fra.1', label: 'Ligue 1' },
    { value: 'por.1', label: 'Liga Portugal' },
    { value: 'ned.1', label: 'Eredivisie' },
    { value: 'uefa.champions', label: 'Champions League' },
    { value: 'uefa.europa', label: 'Europa League' },
    { value: 'uefa.europa.conf', label: 'Conference League' },
    { value: 'esp.copa_del_rey', label: 'Copa del Rey' },
    { value: 'eng.2', label: 'Championship' },
    { value: 'usa.1', label: 'MLS' },
    { value: 'arg.1', label: 'Liga Argentina' },
    { value: 'bra.1', label: 'Brasileirão' },
    { value: 'uru.1', label: 'Liga Uruguaya' },
    { value: 'mex.1', label: 'Liga MX' },
    { value: 'conmebol.libertadores', label: 'Copa Libertadores' },
    { value: 'fifa.world', label: 'World Cup' }
  ];

  var CODES = { HT: LD.N('HT'), FT: LD.N('FT'), AET: LD.N('AET'), PEN: LD.N('Pens'), POSTPONED: LD.N('Postponed'),
    CANCELED: LD.N('Canceled'), SUSPENDED: LD.N('Suspended'), ABANDONED: LD.N('Abandoned'), DELAYED: LD.N('Delayed') };
  // Shorter forms for the narrow status column of the match list.
  var SHORT = { AET: LD.N('ET'), POSTPONED: LD.N('Postp.'), CANCELED: LD.N('Canc.'), SUSPENDED: LD.N('Susp.'),
    ABANDONED: LD.N('Aband.'), DELAYED: LD.N('Delay') };
  var STATS = { possessionPct: LD.N('Possession'), totalShots: LD.N('Shots'), shotsOnTarget: LD.N('Shots on Target'),
    wonCorners: LD.N('Corners'), foulsCommitted: LD.N('Fouls'), offsides: LD.N('Offsides'), yellowCards: LD.N('Yellow Cards'),
    redCards: LD.N('Red Cards'), saves: LD.N('Saves') };
  var RESULTS = { W: LD.N('W'), D: LD.N('D'), L: LD.N('L') };
  // The agent's goal alerts, translated on the iPad (see LD.notificationCard).
  LD.N('Football');
  LD.N('Goal for {team}!');
  LD.N('Kick-off');
  LD.N('Full time');
  LD.N('{home} – {away}');
  LD.N('{home} {homeGoals}–{awayGoals} {away}');
  LD.N('{score} · {minute} {player}');

  var LIVE_MS = 30000;

  // ---- Small pieces ----

  function logo(url, className) {
    if (!url) { return LD.el('div', (className || 'fb-logo') + ' fb-logo-none'); }
    var img = LD.el('img', className || 'fb-logo');
    img.src = LD.tokenUrl('/api/football/logo', 'url', url);
    img.alt = '';
    return img;
  }

  function parseDay(day) {
    var p = day.split('-');
    return new Date(+p[0], +p[1] - 1, +p[2]);
  }

  /** "Today", "Tomorrow", "Yesterday" or "Saturday, December 20", for the Mac's calendar days. */
  function dayLabel(day, today) {
    if (!day) { return ''; }
    var diff = Math.round((parseDay(day) - parseDay(today)) / 86400000);
    if (diff === 0) { return LD.t('Today'); }
    if (diff === 1) { return LD.t('Tomorrow'); }
    if (diff === -1) { return LD.t('Yesterday'); }
    var d = parseDay(day);
    return LD.longDate(d.getDay(), d.getMonth(), d.getDate());
  }

  function status(m, short) {
    if (m.code && CODES[m.code] && (m.state !== 'in' || m.code === 'HT')) { return LD.t((short && SHORT[m.code]) || CODES[m.code]); }
    if (m.state === 'in') { return m.clock || LD.t('Live'); }
    if (m.state === 'post') { return LD.t('FT'); }
    return m.time;
  }

  function score(side) {
    return side && side.score !== null && side.score !== undefined ? String(side.score) : '';
  }

  function involves(m, id) {
    return !!id && ((m.home && m.home.id === id) || (m.away && m.away.id === id));
  }

  /** The match worth showing on its own: one on now, else the next, else the latest. Followed team first. */
  function headline(matches, follow) {
    var mine = follow ? matches.filter(function (m) { return involves(m, follow); }) : [];
    var pool = mine.length ? mine : matches;
    var pick = null;
    LD.each(pool, function (m) { if (!pick && m.state === 'in') { pick = m; } });
    LD.each(pool, function (m) { if (!pick && m.state === 'pre') { pick = m; } });
    return pick || pool[pool.length - 1] || null;
  }

  function teamLine(side, follow, showScore) {
    var line = LD.el('div', 'row fb-team' + (side.id === follow ? ' mine' : '') + (side.winner ? ' won' : ''));
    line.appendChild(logo(side.logo));
    line.appendChild(LD.el('div', 'grow ellipsis', side.name));
    if (showScore) { line.appendChild(LD.el('div', 'fb-goals', score(side))); }
    return line;
  }

  function statusBox(m, short) {
    var box = LD.el('div', 'fb-status ' + m.state);
    if (m.state === 'in') { box.appendChild(LD.el('span', 'fb-live-dot')); }
    box.appendChild(LD.el('span', null, status(m, short)));
    return box;
  }

  /** A list row: status on the left, the two teams stacked with their goals. */
  function matchRow(m, follow, onTap) {
    var row = LD.el('div', 'list-item row fb-match' + (involves(m, follow) ? ' mine' : ''));
    var teams = LD.el('div', 'grow');
    row.appendChild(statusBox(m, true));
    teams.appendChild(teamLine(m.home, follow, m.state !== 'pre'));
    teams.appendChild(teamLine(m.away, follow, m.state !== 'pre'));
    row.appendChild(teams);
    LD.onTap(row, function () { onTap(m); });
    return row;
  }

  /** A wide card: home, score or kick-off time, away. */
  function scoreCard(m, today, onTap) {
    var card = LD.el('div', 'row fb-card');
    var middle = LD.el('div', 'col center fb-card-mid');
    function side(s) {
      var el = LD.el('div', 'col center fb-card-side');
      el.appendChild(logo(s.logo, 'fb-logo big'));
      el.appendChild(LD.el('div', 'fb-card-name ellipsis', s.name));
      return el;
    }
    if (m.state === 'pre') {
      middle.appendChild(LD.el('div', 'fb-card-time', m.time));
      middle.appendChild(LD.el('div', 'fb-card-when ellipsis', dayLabel(m.day, today)));
    } else {
      middle.appendChild(LD.el('div', 'fb-card-score', score(m.home) + ' – ' + score(m.away)));
      middle.appendChild(statusBox(m));
    }
    card.appendChild(side(m.home));
    card.appendChild(middle);
    card.appendChild(side(m.away));
    LD.onTap(card, function () { onTap(m); });
    return card;
  }

  // ---- Match sheet ----

  function eventGlyph(kind) {
    if (kind === 'yellow' || kind === 'red') { return LD.el('div', 'fb-card-glyph ' + kind); }
    if (kind === 'sub') { return LD.icon('arrowUp', 14); }
    var ball = LD.icon('soccer', 15);
    if (kind === 'own') { ball.setAttribute('class', 'fb-own'); }
    return ball;
  }

  function eventText(e) {
    var text = e.player || '';
    if (e.kind === 'pen') { text += ' (' + LD.t('pen.') + ')'; }
    if (e.kind === 'own') { text += ' (' + LD.t('o.g.') + ')'; }
    return text;
  }

  function eventsPane(detail) {
    var pane = LD.el('div');
    var m = detail.match;
    if (!detail.events.length) {
      pane.appendChild(LD.el('div', 'group-footer', m.state === 'pre' ? LD.t('The match hasn’t started.') : LD.t('No goals or cards yet.')));
      return pane;
    }
    var group = LD.el('div', 'group fb-events');
    LD.each(detail.events, function (e) {
      var away = m.away && e.team === m.away.id;
      var row = LD.el('div', 'cell row fb-event' + (away ? ' away' : ''));
      row.appendChild(LD.el('div', 'fb-minute', e.minute));
      var glyph = LD.el('div', 'fb-glyph row center');
      glyph.appendChild(eventGlyph(e.kind));
      row.appendChild(glyph);
      var text = LD.el('div', 'grow');
      text.appendChild(LD.el('div', 'ellipsis', eventText(e)));
      if (e.other) { text.appendChild(LD.el('div', 'fb-other ellipsis', e.other)); }
      row.appendChild(text);
      group.appendChild(row);
    });
    pane.appendChild(group);
    return pane;
  }

  function statsPane(detail) {
    var pane = LD.el('div');
    if (!detail.stats.length) {
      pane.appendChild(LD.el('div', 'group-footer', LD.t('Statistics aren’t available for this match.')));
      return pane;
    }
    var group = LD.el('div', 'group');
    LD.each(detail.stats, function (s) {
      var cell = LD.el('div', 'cell fb-stat');
      var head = LD.el('div', 'row between');
      var pct = s.name === 'possessionPct' ? '%' : '';
      head.appendChild(LD.el('div', 'fb-stat-num', s.home + pct));
      head.appendChild(LD.el('div', 'fb-stat-label', STATS[s.name] ? LD.t(STATS[s.name]) : s.label));
      head.appendChild(LD.el('div', 'fb-stat-num', s.away + pct));
      var a = parseFloat(s.home) || 0;
      var b = parseFloat(s.away) || 0;
      var bar = LD.el('div', 'row fb-bar');
      var left = LD.el('div', 'fb-bar-home');
      var right = LD.el('div', 'fb-bar-away');
      left.style.width = (a + b ? a / (a + b) * 100 : 50) + '%';
      right.style.width = (a + b ? b / (a + b) * 100 : 50) + '%';
      bar.appendChild(left);
      bar.appendChild(right);
      cell.appendChild(head);
      cell.appendChild(bar);
      group.appendChild(cell);
    });
    pane.appendChild(group);
    return pane;
  }

  function lineupsPane(detail) {
    var pane = LD.el('div');
    if (!detail.lineups.length) {
      pane.appendChild(LD.el('div', 'group-footer', LD.t('Lineups aren’t out yet.')));
      return pane;
    }
    var cols = LD.el('div', 'row fb-lineups');
    LD.each(detail.lineups, function (l) {
      var m = detail.match;
      var side = m.home && l.team === m.home.id ? m.home : m.away;
      var col = LD.el('div', 'grow fb-lineup');
      col.appendChild(LD.el('div', 'group-label', (side ? side.name : '') + (l.formation ? ' · ' + l.formation : '')));
      var group = LD.el('div', 'group');
      function player(p) {
        var row = LD.el('div', 'cell row fb-player');
        row.appendChild(LD.el('div', 'fb-number', p.number));
        row.appendChild(LD.el('div', 'grow ellipsis', p.name));
        row.appendChild(LD.el('div', 'fb-pos', p.position));
        group.appendChild(row);
      }
      LD.each(l.starters, player);
      col.appendChild(group);
      if (l.bench.length) {
        col.appendChild(LD.el('div', 'group-label', LD.t('Bench')));
        group = LD.el('div', 'group');
        LD.each(l.bench, player);
        col.appendChild(group);
      }
      cols.appendChild(col);
    });
    pane.appendChild(cols);
    return pane;
  }

  function sheetHead(m, today) {
    var head = LD.el('div', 'fb-sheet-head');
    head.appendChild(scoreCard(m, today, function () {}));
    var goals = LD.el('div', 'row fb-scorers');
    LD.each(['home', 'away'], function (side) {
      var list = LD.el('div', 'grow fb-scorers-' + side);
      LD.each(m.events, function (e) {
        if (e.team === m[side].id && (e.kind === 'goal' || e.kind === 'pen' || e.kind === 'own')) {
          list.appendChild(LD.el('div', 'ellipsis', eventText(e) + ' ' + e.minute));
        }
      });
      goals.appendChild(list);
    });
    head.appendChild(goals);
    if (m.venue) { head.appendChild(LD.el('div', 'fb-venue ellipsis', m.venue)); }
    return head;
  }

  /** Details of one match in a sheet, kept up to date while it is on. */
  function openMatch(m, today) {
    var body = LD.el('div');
    var content = LD.el('div');
    var tab = 0;
    var timer = null;
    body.appendChild(sheetHead(m, today));
    body.appendChild(content);
    LD.message(content, LD.t('Loading…'));

    function show(detail) {
      LD.clear(body);
      body.appendChild(sheetHead(detail.match, detail.today));
      var panes = [
        { label: LD.t('Events'), el: eventsPane(detail) },
        { label: LD.t('Stats'), el: statsPane(detail) },
        { label: LD.t('Lineups'), el: lineupsPane(detail) }
      ];
      var picker = LD.segmented(panes.map(function (p, i) { return { value: i, label: p.label }; }), tab, function (i) {
        tab = i;
        LD.each(panes, function (p, j) { p.el.className = j === i ? '' : 'hidden'; });
      });
      picker.el.className += ' sheet-tabs';
      body.appendChild(picker.el);
      LD.each(panes, function (p, j) {
        p.el.className = j === tab ? '' : 'hidden';
        body.appendChild(p.el);
      });
    }

    function load() {
      if (!document.body.contains(body)) { // the sheet was closed
        clearInterval(timer);
        return;
      }
      LD.api('GET', '/api/football/match?league=' + encodeURIComponent(m.league) + '&id=' + encodeURIComponent(m.id), null, function (err, detail) {
        if (err) {
          LD.message(content, err);
          return;
        }
        show(detail);
        if (detail.match.state !== 'in') { clearInterval(timer); }
      });
    }

    LD.sheet(LD.t('Match'), body);
    load();
    timer = setInterval(load, LIVE_MS);
  }

  // ---- Widget ----

  LD.registerWidget({
    type: 'football',
    name: 'Football',
    icon: 'soccer',
    color: '#1f9d55',
    size: { w: 2, h: 3 },
    refresh: 30,
    permissions: ['football'],
    settings: [
      { key: 'view', label: 'Show', type: 'select', 'default': 'matches', options: [
        { value: 'matches', label: 'Matches' }, { value: 'team', label: 'My Team' }, { value: 'table', label: 'Table' }
      ] },
      { key: 'league', label: 'Competition', type: 'select', 'default': 'esp.1', options: LEAGUES },
      { key: 'team', label: 'Team', type: 'text', 'default': '', placeholder: 'e.g. Real Madrid',
        footer: 'Your team in that competition, for My Team. It is also highlighted in Matches and the Table.' },
      { key: 'alerts', label: 'Goal Alerts', type: 'checkbox', 'default': true,
        footer: 'Notifications for your team’s kick-off, goals and full time.' }
    ],
    create: function (ctx) {
      var s = ctx.settings;
      var compact = ctx.size.h === 1;
      var root = LD.el('div', 'col fill fb');
      var head = LD.el('div', 'row widget-title fb-head');
      var title = LD.el('div', 'grow ellipsis');
      var badge = LD.el('div', 'fb-badge hidden');
      var list = LD.el('div', 'list grow');
      var shown = '';
      var scrolled = false;
      var league = s.league || 'esp.1';
      var leagueName = '';
      LD.each(LEAGUES, function (l) { if (l.value === league) { leagueName = LD.t(l.label); } });

      head.appendChild(LD.icon('soccer', 16));
      head.appendChild(title);
      head.appendChild(badge);
      if (!compact) { root.appendChild(head); }
      root.appendChild(list);
      ctx.el.appendChild(root);
      title.textContent = leagueName;

      function changed(data) {
        var signature = JSON.stringify(data);
        if (signature === shown) { return false; }
        shown = signature;
        LD.clear(list);
        return true;
      }

      function needTeam() {
        LD.clear(list);
        var msg = LD.el('div', 'widget-msg', LD.t('Choose your team in this widget’s settings.'));
        LD.onTap(msg, ctx.openSettings);
        list.appendChild(msg);
      }

      function showLive(matches) {
        var live = matches.filter(function (m) { return m.state === 'in'; }).length;
        badge.textContent = LD.t('{n} live', { n: live });
        badge.className = 'fb-badge' + (live ? '' : ' hidden');
      }

      function renderMatches(data) {
        showLive(data.matches);
        if (!changed(data)) { return; }
        if (compact) {
          var m = headline(data.matches, data.follow);
          if (m) { list.appendChild(scoreCard(m, data.today, function (x) { openMatch(x, data.today); })); }
          return;
        }
        if (!data.matches.length) {
          list.appendChild(LD.el('div', 'widget-msg', LD.t('No matches this week')));
          return;
        }
        var day = null;
        var target = null;
        LD.each(data.matches, function (m) {
          if (m.day !== day) {
            day = m.day;
            list.appendChild(LD.el('div', 'fb-day', dayLabel(m.day, data.today)));
          }
          var row = matchRow(m, data.follow, function (x) { openMatch(x, data.today); });
          if (!target && (m.state === 'in' || (m.state === 'pre' && m.day >= data.today))) { target = row; }
          list.appendChild(row);
        });
        // Open on what's on now or next, not on yesterday's results.
        if (!scrolled && target) {
          scrolled = true;
          list.scrollTop = Math.max(0, target.offsetTop - list.offsetTop - 28);
        }
      }

      function standing(card) {
        var at = card.position;
        return at && at.rank ? LD.t('Position {rank} \u00B7 {points} pts', { rank: at.rank, points: at.points }) : card.standing;
      }

      function renderTeam(card) {
        showLive(card.match ? [card.match] : []);
        if (!changed(card)) { return; }
        if (!compact) {
          var top = LD.el('div', 'row fb-team-head');
          top.appendChild(logo(card.logo, 'fb-logo big'));
          var names = LD.el('div', 'grow');
          names.appendChild(LD.el('div', 'fb-team-name ellipsis', card.name));
          names.appendChild(LD.el('div', 'fb-standing ellipsis', standing(card)));
          top.appendChild(names);
          list.appendChild(top);
        }
        if (card.match) {
          if (!compact) { list.appendChild(LD.el('div', 'fb-day', card.match.state === 'in' ? LD.t('Live') : LD.t('Next Match'))); }
          list.appendChild(scoreCard(card.match, card.today, function (x) { openMatch(x, card.today); }));
        } else if (compact) {
          list.appendChild(LD.el('div', 'widget-msg', card.name + ' · ' + standing(card)));
        }
        if (compact || !card.recent.length) { return; }
        list.appendChild(LD.el('div', 'fb-day', LD.t('Form')));
        var chips = LD.el('div', 'row fb-form');
        LD.each(card.recent.slice().reverse(), function (r) {
          chips.appendChild(LD.el('div', 'fb-chip ' + r.result, LD.t(RESULTS[r.result])));
        });
        list.appendChild(chips);
        if (ctx.size.h < 4) { return; }
        LD.each(card.recent, function (r) {
          var row = LD.el('div', 'list-item row fb-result');
          row.appendChild(LD.el('div', 'fb-chip small ' + r.result, LD.t(RESULTS[r.result])));
          row.appendChild(logo(r.opponentLogo));
          row.appendChild(LD.el('div', 'grow ellipsis', (r.home ? '' : '@ ') + r.opponent));
          row.appendChild(LD.el('div', 'fb-goals', r.goalsFor + '–' + r.goalsAgainst));
          list.appendChild(row);
        });
      }

      function renderTable(data) {
        badge.className = 'fb-badge hidden';
        if (!changed(data)) { return; }
        var wide = ctx.size.w >= 3;
        if (compact) {
          LD.each(data.groups, function (g) {
            LD.each(g.rows, function (r) {
              if (r.id === data.follow) {
                list.appendChild(LD.el('div', 'widget-msg', LD.t('{rank}. {team} · {points} pts', { rank: r.rank, team: r.name, points: r.points })));
              }
            });
          });
          if (!list.firstChild) { list.appendChild(LD.el('div', 'widget-msg', leagueName)); }
          return;
        }
        var mine = null;
        LD.each(data.groups, function (g) {
          if (data.groups.length > 1) { list.appendChild(LD.el('div', 'fb-day', g.name)); }
          var header = LD.el('div', 'row fb-row fb-row-head');
          header.appendChild(LD.el('div', 'fb-rank', '#'));
          header.appendChild(LD.el('div', 'grow', LD.t('Team')));
          var cols = wide ? [LD.t('P'), LD.t('W'), LD.t('D'), LD.t('L'), LD.t('GD'), LD.t('Pts')] : [LD.t('P'), LD.t('GD'), LD.t('Pts')];
          LD.each(cols, function (c) { header.appendChild(LD.el('div', 'fb-num', c)); });
          list.appendChild(header);
          LD.each(g.rows, function (r) {
            var row = LD.el('div', 'row fb-row' + (r.id === data.follow ? ' mine' : ''));
            var rank = LD.el('div', 'fb-rank', String(r.rank));
            if (r.note && r.note.color) { rank.style.borderLeftColor = r.note.color; }
            row.appendChild(rank);
            row.appendChild(logo(r.logo));
            row.appendChild(LD.el('div', 'grow ellipsis', wide ? r.name : (r.abbr || r.name)));
            var values = wide ? [r.played, r.won, r.drawn, r.lost, r.gd, r.points] : [r.played, r.gd, r.points];
            LD.each(values, function (v, i) {
              row.appendChild(LD.el('div', 'fb-num' + (i === values.length - 1 ? ' pts' : ''), String(v)));
            });
            if (r.id === data.follow) { mine = row; }
            list.appendChild(row);
          });
        });
        if (!scrolled && mine) {
          scrolled = true;
          list.scrollTop = Math.max(0, mine.offsetTop - list.offsetTop - list.clientHeight / 2);
        }
      }

      function query() {
        return '?league=' + encodeURIComponent(league) + (s.team ? '&team=' + encodeURIComponent(s.team) : '');
      }

      function fail(err) {
        shown = '';
        LD.message(list, err);
      }

      return {
        refresh: function (done) {
          var view = s.view || 'matches';
          if (view === 'team' && !s.team) {
            needTeam();
            done();
            return;
          }
          var path = view === 'team' ? '/api/football/team' : view === 'table' ? '/api/football/table' : '/api/football/scores';
          ctx.api('GET', path + query(), null, function (err, data) {
            if (err) {
              fail(err);
            } else if (view === 'team') {
              renderTeam(data);
            } else if (view === 'table') {
              renderTable(data);
            } else {
              renderMatches(data);
            }
            done();
          });
        }
      };
    }
  });
})();
