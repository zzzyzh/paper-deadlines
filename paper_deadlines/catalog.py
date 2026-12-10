"""Journals tracked alongside the aideadlines conference list.

Links point to the publishers' own pages. `fetch` lists pages that answer plain HTTP clients;
ScienceDirect and IEEE Xplore block them, so those journals keep their links without parsing.
"""

IEEE_TEMPLATE = 'https://www.ieee.org/conferences/publishing/templates.html'
ELSEVIER_TEMPLATE = 'https://www.elsevier.com/researcher/author/policies-and-guidelines/latex-instructions'
SPRINGER_TEMPLATE = 'https://www.springernature.com/gp/authors/campaigns/latex-author-support'
ACL_TEMPLATE = 'https://github.com/acl-org/acl-style-files'


def sd(slug):
    base = f'https://www.sciencedirect.com/journal/{slug}'
    return {'home': base, 'guide': base + '/publish/guide-for-authors', 'cfp': base + '/special-issues',
            'template': ELSEVIER_TEMPLATE}


def springer(number, code):
    base = f'https://link.springer.com/journal/{number}'
    return {'home': base, 'guide': base + '/submission-guidelines', 'cfp': base + '/collections',
            'template': SPRINGER_TEMPLATE, 'submit': f'https://www.editorialmanager.com/{code}/'}


JOURNALS = [
    {'abbr': 'TPAMI', 'name': 'IEEE Transactions on Pattern Analysis and Machine Intelligence', 'subs': ['ML', 'CV'],
     'links': {'home': 'https://www.computer.org/csdl/journal/tp',
               'guide': 'https://www.computer.org/csdl/journal/tp/write-for-us/10',
               'cfp': 'https://www.computer.org/csdl/journal/tp/call-for-papers', 'template': IEEE_TEMPLATE,
               'submit': 'https://mc.manuscriptcentral.com/tpami-cs'}, 'fetch': ['cfp']},
    {'abbr': 'IJCV', 'name': 'International Journal of Computer Vision', 'subs': ['CV'],
     'links': springer(11263, 'visi'), 'fetch': ['guide', 'cfp']},
    {'abbr': 'JMLR', 'name': 'Journal of Machine Learning Research', 'subs': ['ML'],
     'links': {'home': 'https://www.jmlr.org/', 'guide': 'https://www.jmlr.org/author-info.html',
               'template': 'https://www.jmlr.org/format/format.html', 'submit': 'https://jmlr.csail.mit.edu/manudb/'},
     'fetch': ['guide', 'template']},
    {'abbr': 'AIJ', 'name': 'Artificial Intelligence', 'subs': ['ML'],
     'links': {**sd('artificial-intelligence'), 'submit': 'https://www.editorialmanager.com/artint/'}, 'fetch': []},
    {'abbr': 'TIP', 'name': 'IEEE Transactions on Image Processing', 'subs': ['CV'],
     'links': {'home': 'https://signalprocessingsociety.org/publications-resources/ieee-transactions-image-processing',
               'guide': 'https://signalprocessingsociety.org/publications-resources/information-authors',
               'template': IEEE_TEMPLATE, 'submit': 'https://mc.manuscriptcentral.com/tip-ieee'}, 'fetch': ['guide']},
    {'abbr': 'TNNLS', 'name': 'IEEE Transactions on Neural Networks and Learning Systems', 'subs': ['ML'],
     'links': {'home': 'https://cis.ieee.org/publications/t-neural-networks-and-learning-systems',
               'guide': 'https://ieeexplore.ieee.org/xpl/aboutJournal.jsp?punumber=5962385',
               'template': IEEE_TEMPLATE, 'submit': 'https://mc.manuscriptcentral.com/tnnls-ieee'}, 'fetch': []},
    {'abbr': 'MLJ', 'name': 'Machine Learning', 'subs': ['ML'], 'links': springer(10994, 'mach'),
     'fetch': ['guide', 'cfp']},
    {'abbr': 'PR', 'name': 'Pattern Recognition', 'subs': ['CV'],
     'links': {**sd('pattern-recognition'), 'submit': 'https://www.editorialmanager.com/pr/'}, 'fetch': []},
    {'abbr': 'CVIU', 'name': 'Computer Vision and Image Understanding', 'subs': ['CV'],
     'links': {**sd('computer-vision-and-image-understanding'), 'submit': 'https://www.editorialmanager.com/cviu/'},
     'fetch': []},
    {'abbr': 'TCSVT', 'name': 'IEEE Transactions on Circuits and Systems for Video Technology', 'subs': ['CV'],
     'links': {'home': 'https://ieee-cas.org/publication/tcsvt',
               'guide': 'https://ieeexplore.ieee.org/xpl/aboutJournal.jsp?punumber=76',
               'template': IEEE_TEMPLATE, 'submit': 'https://mc.manuscriptcentral.com/tcsvt-ieee'}, 'fetch': ['home']},
    {'abbr': 'TMM', 'name': 'IEEE Transactions on Multimedia', 'subs': ['CV'],
     'links': {'home': 'https://signalprocessingsociety.org/publications-resources/ieee-transactions-multimedia',
               'guide': 'https://ieeexplore.ieee.org/xpl/aboutJournal.jsp?punumber=6046',
               'template': IEEE_TEMPLATE, 'submit': 'https://mc.manuscriptcentral.com/tmm-ieee'}, 'fetch': ['home']},
    {'abbr': 'TACL', 'name': 'Transactions of the Association for Computational Linguistics', 'subs': ['NLP'],
     'links': {'home': 'https://transacl.org/index.php/tacl',
               'guide': 'https://transacl.org/index.php/tacl/about/submissions', 'template': ACL_TEMPLATE,
               'submit': 'https://transacl.org/index.php/tacl/submission/wizard'}, 'fetch': ['guide']},
    {'abbr': 'CL', 'name': 'Computational Linguistics', 'subs': ['NLP'],
     'links': {'home': 'https://cljournal.org/index.php/cljournal',
               'guide': 'https://cljournal.org/index.php/cljournal/about/submissions', 'template': ACL_TEMPLATE,
               'submit': 'https://cljournal.org/index.php/cljournal/about/submissions'}, 'fetch': ['guide']},
    {'abbr': 'TASLP', 'name': 'IEEE/ACM Transactions on Audio, Speech and Language Processing', 'subs': ['NLP'],
     'links': {'home': 'https://signalprocessingsociety.org/publications-resources/'
                       'ieee-transactions-audio-speech-and-language-processing',
               'guide': 'https://ieeexplore.ieee.org/xpl/aboutJournal.jsp?punumber=6570655',
               'template': IEEE_TEMPLATE, 'submit': 'https://mc.manuscriptcentral.com/taslp-ieee'}, 'fetch': ['home']},
    {'abbr': 'T-RO', 'name': 'IEEE Transactions on Robotics', 'subs': ['RO'],
     'links': {'home': 'https://www.ieee-ras.org/publications/t-ro', 'template': IEEE_TEMPLATE,
               'submit': 'https://mc.manuscriptcentral.com/tro-ieee'}, 'fetch': []},
    {'abbr': 'RA-L', 'name': 'IEEE Robotics and Automation Letters', 'subs': ['RO'],
     'links': {'home': 'https://www.ieee-ras.org/publications/ra-l', 'template': IEEE_TEMPLATE,
               'submit': 'https://mc.manuscriptcentral.com/ral-ieee'}, 'fetch': []},
    {'abbr': 'TMI', 'name': 'IEEE Transactions on Medical Imaging', 'subs': ['CV'],
     'links': {'home': 'https://ieeetmi.org/', 'guide': 'https://ieeetmi.org/submission-checklist/',
               'template': IEEE_TEMPLATE, 'submit': 'https://mc.manuscriptcentral.com/tmi-ieee'}, 'fetch': ['guide']},
    {'abbr': 'MedIA', 'name': 'Medical Image Analysis', 'subs': ['CV'],
     'links': {**sd('medical-image-analysis'), 'submit': 'https://www.editorialmanager.com/media/'}, 'fetch': []},
]

# aideadlines titles that differ from the CCF directory's abbreviation.
CCF_ALIASES = {'ACM SIGGRAPH': 'SIGGRAPH'}
