# Confirmação Yes e No

O diálogo separado `messagebox.xml` também usa a borda das descrições. Ele traz botões Sim e Não com três estados.

O cliente monta os botões a partir de interfaces\tmpl_msgbox.xml. Os rótulos vêm de interfaces\msgbox.stf (6 e 7). A pergunta sobre voltar à seleção de personagem está em interfaces\ingame.stf (202). O arquivo confirm.xml contém outro diálogo com botões verticais. O login usa tmpl_msgbox_login.xml e a variante version01 tem seus próprios modelos.

Causa do botão que sumia ao passar o mouse: o cliente usa `Button\ButtonHover.tga` no realce dos botões criados a partir do modelo. O servidor não traz esse arquivo e a base da interface antiga trazia uma cópia com alfa 0 em toda a superfície, então o fundo ficava invisível sob o cursor e só o texto aparecia. `prompt_grupo.py` grava nesse caminho o mesmo realce vermelho de `0ZiG\bag\confirmacao_realce.tga` (centro opaco). Trocar só as imagens do XML não resolvia. A mudança vale para qualquer botão que use esse realce. Falta confirmar no jogo, passando o cursor sobre Sim e Não e sobre os botões de um convite de grupo.

O campo moldura_imagem aponta para a mesma textura de tmpl_hint. Em texturas_derivadas, o item dica_vermelha.dds controla a borda de ambos. Preserve o canal alfa e o tamanho original para evitar mudanças nas descrições. A mensagem e os rótulos usam branco com contorno preto.

Após empacotar, execute **python -m testes.tema.testar_prompt** em tema_yakuza. A conferência estática cobre a moldura, o comando, os rótulos e a visibilidade dos recursos. No jogo, abra a confirmação de voltar à seleção, mova o cursor entre Sim e Não e cancele com Não. Faça a mesma conferência visual em um convite de grupo.
