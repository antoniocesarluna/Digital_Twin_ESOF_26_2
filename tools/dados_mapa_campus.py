"""Inventário do Campus Higienópolis lido do mapa oficial de 2024 (G1).

Posições em pixels do mapa (2048 x 1456), lidas no centro do marcador numerado.
Nomes e homenageados conforme as legendas "Edifícios internos" e "Edifícios externos".
Os números 07, 15, 34 e 39 aparecem no desenho sem legenda (achado A6); 08 e 14 estão
na legenda mas não no desenho, e por isso não entram. O 101 também não tem legenda nem
endereço e fica de fora, porque uma externa exige endereço (INV-14/INV-15).
"""

# numero, nome, homenageado, categoriaUso, unidades ocupantes, x, y
INTERNAS = [
    (1, "Centro Histórico e Cultural Mackenzie (CHCM)", "Ed. John Theron Mackenzie", "cultural", ["CHCM"], 610, 157),
    (2, "Biblioteca Central", "Ed. George Alexander", "cultural", ["Biblioteca Central"], 653, 203),
    (3, "Faculdade de Direito (FDIR)", "Ed. Horace Manley Lane", "ensino", ["FDIR"], 695, 256),
    (4, "Escola de Engenharia (EE)", "Ed. Alfred Cownley Slater", "ensino", ["EE"], 735, 311),
    (5, "Escola de Engenharia (EE)", "Ed. William Alfred Waddel", "ensino", ["EE"], 762, 381),
    (6, "Escola de Engenharia (EE)", "Ed. Henrique Pegado", "ensino", ["EE"], 674, 452),
    (7, "Edificação nº 07 (sem legenda no mapa)", None, "misto", [], 619, 423),
    (10, "Chamberlain", "Ed. Rev. George Whitehill Chamberlain", "misto", [], 580, 407),
    (11, "Capela", "Ed. José Manuel da Conceição", "religioso", ["Capela"], 423, 345),
    (12, "Centro Mackenzie de Liberdade Econômica (CMLE)", None, "pesquisa", ["CMLE"], 362, 338),
    (13, "Atendimento Financeiro ao Aluno", None, "administrativo", ["Atendimento Financeiro ao Aluno"], 274, 378),
    (15, "Edificação nº 15 (sem legenda no mapa)", None, "misto", [], 306, 423),
    (16, "Centro de Educação, Filosofia e Teologia (CEFT)", "Ed. Márcia P. Brown", "ensino", ["CEFT"], 330, 471),
    (17, "Colégio Presbiteriano Mackenzie", None, "educacao-basica", ["Colégio Presbiteriano Mackenzie"], 365, 442),
    (18, "Colégio Presbiteriano Mackenzie", "Ed. Erasmo Carvalho Braga", "educacao-basica", ["Colégio Presbiteriano Mackenzie"], 279, 466),
    (19, "Auditório Ruy Barbosa / Colégio Presbiteriano Mackenzie", "Ed. Ashbel Green Simonton", "misto",
     ["Auditório Ruy Barbosa", "Colégio Presbiteriano Mackenzie"], 436, 490),
    (20, "Ginásio de Esportes", "Ed. Edward Horatio Weeden", "esportivo", ["Ginásio de Esportes"], 525, 573),
    (23, "Laboratórios da Faculdade de Arquitetura e Urbanismo (FAU)", None, "pesquisa", ["FAU"], 756, 503),
    (24, "Escola de Engenharia (EE)", "Ed. Benjamin Harris Hunnicutt", "ensino", ["EE"], 692, 551),
    (25, "Centro de Educação, Filosofia e Teologia (CEFT)", "Ed. Esther de Figueiredo Ferraz", "ensino", ["CEFT"], 650, 643),
    (28, "Laboratórios EE / Programas de Pós-Graduação CCBS e CCL", None, "pesquisa", ["EE", "CCBS", "CCL"], 584, 673),
    (29, "Quadras Poliesportivas", None, "esportivo", [], 572, 763),
    (30, "MACKGRAPHE", "Ed. Lawson Annesley", "pesquisa", ["MACKGRAPHE"], 645, 739),
    (33, "Laboratórios da Escola de Engenharia (EE)", "Ed. Rev. Mattathias Gomes dos Santos", "pesquisa", ["EE"], 747, 755),
    (34, "Edificação nº 34 (sem legenda no mapa)", None, "misto", [], 742, 831),
    (35, "Achados e Perdidos / Almoxarifado / Serviço de Apoio / Segurança / SUINF", None, "administrativo",
     ["Achados e Perdidos", "Almoxarifado", "Serviço de Apoio", "Segurança", "SUINF"], 766, 893),
    (37, "Laboratórios da Escola de Engenharia (EE)", None, "pesquisa", ["EE"], 775, 793),
    (38, "Centro de Ciências Biológicas e da Saúde (CCBS)", "Ed. Rev. Amantino Adorno Vassão", "ensino", ["CCBS"], 872, 791),
    (39, "Edificação nº 39 (sem legenda no mapa)", None, "misto", [], 1017, 893),
    (43, "Colégio Presbiteriano Mackenzie", None, "educacao-basica", ["Colégio Presbiteriano Mackenzie"], 153, 492),
    (44, "Colégio Presbiteriano Mackenzie", "Ed. Mary Annesley Chamberlain", "educacao-basica", ["Colégio Presbiteriano Mackenzie"], 241, 565),
    (45, "Centro de Ciências Sociais e Aplicadas (CCSA)", "Ed. Rev. Modesto Carvalhosa", "ensino", ["CCSA"], 408, 668),
    (46, "Colégio Presbiteriano Mackenzie", "Ed. Mary Annesley Chamberlain", "educacao-basica", ["Colégio Presbiteriano Mackenzie"], 251, 718),
    (48, "Colégio Presbiteriano Mackenzie / UPM / IPM / Incubadora de Empresas Mackenzie", None, "misto",
     ["Colégio Presbiteriano Mackenzie", "UPM", "IPM", "Incubadora de Empresas Mackenzie"], 313, 846),
    (49, "Universidade Presbiteriana Mackenzie (UPM)", "Ed. Clara Schurig e Ed. José Carlos Rodrigues", "ensino", ["UPM"], 323, 928),
    (50, "Chancelaria / CHCM / Instituto Presbiteriano Mackenzie (IPM)", None, "administrativo", ["Chancelaria", "CHCM", "IPM"], 498, 950),
]

# numero (= número do endereço), nome, homenageado, categoriaUso, unidades, logradouro, slug, x, y
EXTERNAS = [
    (44, "Centro Presbiteriano de Pós-Graduação Andrew Jumper", "Ed. Miguel Torres", "ensino",
     ["Centro Presbiteriano de Pós-Graduação Andrew Jumper"], "Rua Maria Borba", "maria-borba", 1435, 731),
    (85, "Diretórios", None, "administrativo", ["Diretórios"], "Rua Piauí", "piaui", 143, 918),
    (117, "Graduação / Pós-Graduação", "Ed. Baronesa Maria Antônia da Silva Ramos", "ensino", ["Graduação", "Pós-Graduação"],
     "Rua Maria Antônia", "maria-antonia", 1114, 837),
    (139, "CLEM / PPI / Lab. FAU / Lab. Matemática / Lab. HP / CIEE / Administrativo", None, "misto",
     ["CLEM", "PPI", "FAU", "CIEE"], "Rua Maria Antônia", "maria-antonia", 1045, 721),
    (143, "Centro de Comunicação e Letras (CCL)", "Ed. Rev. Wilson de Souza Lopes", "ensino", ["CCL"], "Rua Piauí", "piaui", 143, 801),
    (181, "Clínicas — CCBS", "Ed. Luiz Carlos Salomão", "misto", ["CCBS"], "Rua Piauí", "piaui", 107, 716),
    (691, "Liga Atlética Mackenzie / Atléticas", None, "esportivo", ["Liga Atlética Mackenzie"], "Rua Major Sertório", "major-sertorio", 941, 181),
    (733, "Empresa Júnior Mackenzie Consultoria", None, "misto", ["Empresa Júnior Mackenzie Consultoria"],
     "Rua Major Sertório", "major-sertorio", 876, 167),
    (745, "Empresa Júnior Engenharia Mackenzie", None, "misto", ["Empresa Júnior Engenharia Mackenzie"],
     "Rua Major Sertório", "major-sertorio", 835, 156),
    (847, "Pós-Graduação Lato Sensu", None, "ensino", ["Pós-Graduação Lato Sensu"], "Rua da Consolação", "consolacao", 1191, 1055),
    (993, "Juizado Especial Cível", None, "administrativo", ["Juizado Especial Cível"], "Rua da Consolação", "consolacao", 818, 1108),
]

# Portarias: número, logradouro, número do endereço, posição aproximada (ajustada ao perímetro no gerador)
PORTARIAS = [
    (2, "Rua Itambé", "143", 279, 325), (3, "Rua Maria Antônia", "307", 830, 345), (4, "Rua Itambé", "45", 512, 130),
    (5, "Rua Piauí", "192", 162, 657), (6, "Rua Piauí", "130", 210, 802),
]

# Vias públicas adicionais (eixo esquemático, fora do perímetro)
VIAS = [
    ("rua-maria-antonia", "Rua Maria Antônia", [(600, 62), (865, 345), (1010, 600), (1300, 950)]),
    ("rua-piaui", "Rua Piauí", [(100, 470), (280, 1080)]),
    ("rua-maria-borba", "Rua Maria Borba", [(1380, 800), (1640, 775)]),
    ("rua-cesario-mota-jr", "Rua Dr. Cesário Mota Jr.", [(1420, 600), (1365, 960)]),
    ("rua-major-sertorio", "Rua Major Sertório", [(700, 95), (1060, 185)]),
]

# Áreas verdes adicionais: id, nome, cobertura, polígono em pixels
AREAS_VERDES = [
    ("jardim-38-41", "Jardim entre os edifícios 38 e 41", "jardim", [(905, 828), (945, 828), (945, 878), (905, 878)]),
    ("jardim-rua-piaui", "Jardim lateral da Rua Piauí", "arborea", [(190, 668), (222, 668), (230, 755), (208, 755)]),
]

# Pontos de interesse adicionais: id, nome, categoria, edificação de referência, x, y
PONTOS = [
    ("quadras-esportivas-52", "Quadras Esportivas", "quadra-esportiva", None, 433, 846),
    ("auditorio-ruy-barbosa", "Auditório Ruy Barbosa", "auditorio", "19", 436, 490),
]
