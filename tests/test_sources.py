from paper_deadlines import sources
from paper_deadlines.milestones import finalize, kind, merge, make

CCF_PAGE = '''
<ul class="navtop"><li><a href="/x">CCF推荐国际学术刊物目录</a></li></ul>
<h4 align="center">中国计算机学会推荐国际学术刊物</h4><h4 align="center">(●&#32;人工智能)</h4>
<h3 id="1" class="m-tit1">A类</h3><ul class="g-ul x-list3">
<li><div style="width:5%;">1</div><div class="sname">TPAMI</div><div>IEEE Transactions on Pattern Analysis and Machine Intelligence</div>
<div>IEEE</div><div><a href="http://dblp.uni-trier.de/db/journals/pami/">http://dblp.uni-trier.de/db/journals/pami/</a></div>
<script>console.log(1);</script></li></ul>
<h3 id="2" class="m-tit1">B类</h3><ul class="g-ul x-list3">
<li><div>1</div><div class="sname">&nbsp;</div><div>Machine Learning</div><div>Springer</div><div><a href="#">dblp</a></div></li>
<li><div>2</div><div class="sname">CL</div><div>Computational Linguistics</div><div>MIT Press</div><div>x</div></li></ul>
<h4 align="center">中国计算机学会推荐国际学术刊物</h4><h4 align="center">(●&#32;软件工程/系统软件/程序设计语言)</h4>
<h3 id="5" class="m-tit1">C类</h3><ul class="g-ul x-list3">
<li><div>1</div><div class="sname">CL</div><div>Computer Languages, Systems and Structures</div><div>Elsevier</div><div>x</div></li></ul>
<h4 align="center">中国计算机学会推荐国际学术会议</h4><h4 align="center">(●&#32;人工智能)</h4>
<h3 id="3" class="m-tit1">A类</h3><ul class="g-ul x-list3">
<li><div>1</div><div class="sname">CVPR</div><div>IEEE/CVF Computer Vision and Pattern Recognition Conference</div><div>IEEE</div><div>x</div></li>
<li><div>2</div><div class="sname">NeurIPS</div><div>Conference on Neural Information Processing Systems</div><div>MIT Press</div><div>x</div></li></ul>
<h3 id="4" class="m-tit1">C类</h3><ul class="g-ul x-list3">
<li><div>1</div><div class="sname">IROS</div><div>IEEE\\RSJ International Conference on Intelligent Robots and Systems</div><div>IEEE</div><div>x</div></li></ul>
'''

AIDEADLINES_PAGE = '''
<div id="cvpr27" class="ConfItem  CV-conf ">
  <span class="conf-title"><a title="Deadline Details" href="/conference?id=cvpr27">CVPR 2027</a></span>
  <a title="Conference Website" href="https://cvpr.thecvf.com/Conferences/2027" target="_blank"><img></a>
  <div class="desc">IEEE/CVF Conference on Computer Vision and Pattern Recognition</div>
  <span class="conf-date">June 22-24, 2027.</span>
  <span class="conf-place"><a href="http://maps.google.com/?q=Seattle">Seattle, WA, United States</a>.</span>
  <div class="note"><b>Note: </b>Abstract deadline on 2026-11-10 23:59:59 UTC-12!</div>
  <span data-sub="CV" class="conf-sub CV-tag"></span>
</div>
<div id="icassp27" class="ConfItem  SP-conf ">
  <span class="conf-title"><a href="/conference?id=icassp27">ICASSP 2027</a></span>
  <span data-sub="SP" class="conf-sub SP-tag"></span>
</div>
<div id="iros27" class="ConfItem  RO-conf ">
  <span class="conf-title"><a href="/conference?id=iros27">IROS 2027</a></span>
  <a title="Conference Website" href="https://www.iros2027.org/" target="_blank"><img></a>
  <div class="desc">IEEE/RSJ International Conference on Intelligent Robots and Systems</div>
  <span data-sub="RO" class="conf-sub RO-tag"></span>
</div>
<script>
  $('#cvpr27 .CV-tag').html(sub2name["CV"]);
  var timezone = "UTC-12" ;
  var confDate = moment.tz("2026-11-16 23:59:59", timezone);
  $('#cvpr27 .timer').countdown(confDate.toDate(), function (event) {});
</script>
'''


def test_ccf_directory_rows_keep_kind_rank_and_category():
    rows = sources.parse_ccf(CCF_PAGE)
    assert [(r['abbr'], r['kind'], r['rank']) for r in rows] == [
        ('TPAMI', 'journal', 'A'), ('', 'journal', 'B'), ('CL', 'journal', 'B'), ('CL', 'journal', 'C'),
        ('CVPR', 'conference', 'A'), ('NeurIPS', 'conference', 'A'),
        ('IROS', 'conference', 'C')]
    assert rows[0]['category'] == '人工智能' and rows[1]['name'] == 'Machine Learning'


def test_aideadlines_keeps_only_ml_cv_nlp_ro_with_deadlines():
    rows = sources.parse_aideadlines(AIDEADLINES_PAGE)
    assert [r['id'] for r in rows] == ['cvpr27', 'iros27']
    cvpr = rows[0]
    assert (cvpr['name'], cvpr['year'], cvpr['subs']) == ('CVPR', 2027, ['CV'])
    assert (cvpr['deadline'], cvpr['timezone']) == ('2026-11-16 23:59:59', 'UTC-12')
    assert cvpr['date'] == 'June 22-24, 2027' and cvpr['place'] == 'Seattle, WA, United States'
    assert rows[1]['deadline'] is None


def test_catalog_matches_ccf_by_abbreviation_or_full_name():
    venues = {v['id']: v for v in sources.build_catalog(sources.parse_ccf(CCF_PAGE),
                                                        sources.parse_aideadlines(AIDEADLINES_PAGE))}
    assert venues['cvpr']['ccf']['rank'] == 'A' and venues['iros']['ccf']['rank'] == 'C'
    assert venues['tpami']['ccf']['rank'] == 'A' and venues['mlj']['ccf']['rank'] == 'B'
    assert venues['ra-l']['ccf'] is None
    assert (venues['cl']['ccf']['rank'], venues['cl']['ccf']['category']) == ('B', '人工智能')
    assert list(venues['cvpr']['editions']) == ['2027']


def test_baseline_reads_deadline_and_noted_abstract_deadline():
    entry = sources.parse_aideadlines(AIDEADLINES_PAGE)[0]
    rows = sources.baseline([entry])
    assert [(m['kind'], m['at']) for m in rows] == [('paper', '2026-11-17T19:59:59+08:00'),
                                                    ('abstract', '2026-11-11T19:59:59+08:00')]
    assert all(m['source'] == 'aideadlines' for m in rows)


def test_milestone_kinds():
    assert kind('Paper Registration Deadline') == 'abstract'
    assert kind('Full Paper Submission Deadline') == 'paper'
    assert kind('Supplementary Materials Deadline') == 'supplementary'
    assert kind('Author + Reviewer + AC Discussion Period Starts') == 'rebuttal'
    assert kind('Paper Author Notifications') == 'notification'
    assert kind('Paper Submission Opens for Main Conference') == 'other'
    assert kind('Paper Presentation Site Preference Form Deadline') == 'other'
    assert kind('Suggested OpenReview Account Creation Deadline') == 'other'
    assert kind('Camera ready deadline') == 'camera'
    assert kind('Deadline for Reviews') == 'other'
    assert kind('AC-Reviewer Discussion Starts') == 'other'
    assert kind('Reviewer + AC Discussion Period Starts') == 'other'
    assert kind('Deadline to Acknowledge Author Response') == 'other'
    assert kind('Author Reviewer Discussion Ends') == 'rebuttal'


def test_official_rows_win_and_disagreements_are_flagged():
    official = [make('Submission Deadline', at='2026-11-14T19:59:59+08:00')]
    baseline = [make('Paper deadline', at='2026-11-17T19:59:59+08:00', source='aideadlines', kind_='paper'),
                make('Abstract deadline', at='2026-11-11T19:59:59+08:00', source='aideadlines')]
    rows = finalize(merge(official, baseline))
    assert [(m['key'], m['source']) for m in rows] == [('abstract-deadline', 'aideadlines'),
                                                       ('submission-deadline', 'official')]
    assert 'aideadlines' in rows[1]['check']
