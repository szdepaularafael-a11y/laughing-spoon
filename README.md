# Blorple NEXUS OMEGA — projeto de build

Este repositório **não contém** o APK original do Blorple (não posso
redistribuí-lo). Ele contém o script que aplica as modificações e um
workflow do GitHub Actions que monta e assina o APK final — tudo em
Python puro, sem precisar do Android SDK.

## Como usar

1. Baixe o Blorple original (arm64-v8a) e coloque o arquivo `.apk` dentro
   da pasta `original/` deste repositório, com esse nome exato de pasta.
2. Como o arquivo passa de 100 MB, o GitHub exige **Git LFS** para esse
   tipo de arquivo:
   ```bash
   git lfs install
   git lfs track "original/*.apk"
   git add .gitattributes original/SeuBlorple.apk
   git commit -m "add original apk"
   git push
   ```
3. Vá em **Actions → Build Blorple NEXUS OMEGA APK → Run workflow**
   (ou simplesmente dê push — o workflow roda sozinho quando o `.apk`
   muda).
4. Quando terminar, baixe o resultado em **Actions → (a execução) →
   Artifacts → Blorple-NEXUS-OMEGA**.

## O que o script muda (`patch_blorple.py`)

- 4 prompts de sistema internos (assistente padrão, designer UX/UI,
  tradutor, e o agente de código "Blorple Code") — trocados por
  versões no estilo NEXUS OMEGA X, dentro do mesmo espaço de bytes
  que o original reservava para cada um.
- Desativa a tela "Modified copy" (checagem de assinatura).
- Recolore o logo interno do app e adiciona um anel ciano.
- Reassina o APK com uma chave nova (gerada automaticamente a cada
  build) — por isso é preciso desinstalar o Blorple original antes de
  instalar essa versão no celular.

## Limitações honestas

- Isto **não é** um decompilador completo (não gera código Kotlin/Dart
  legível) — é um remontador binário que troca pedaços específicos e
  já verificados do APK. Qualquer coisa fora desses 4 pontos (design
  de tela, velocidade, "inteligência" do modelo) não é algo que um
  patch binário consiga mudar; isso depende do projeto-fonte real do
  Blorple, que não está disponível aqui.
- Se uma futura versão do Blorple mudar esses textos/offsets, o script
  avisa no log ("[aviso] marcador não encontrado") em vez de quebrar
  silenciosamente.
