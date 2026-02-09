(CLIP):

```
pip install transformers torch torchvision
```
```
from transformers import CLIPProcessor, CLIPModel

model_name = "openai/clip-vit-base-patch32"

model = CLIPModel.from_pretrained(model_name)
processor = CLIPProcessor.from_pretrained(model_name)

print("CLIP ViT-B/32 loaded")
```

(rembg):
```pip install rembg onnxruntime pillow```

(Weaviate):
```docker pull semitechnologies/weaviate```

```docker run -d -p 8099:8080 --name weaviate semitechnologies/weaviate:latest```

```pip install weaviate-client```

(Ollama):
```docker run -d -v ollama:/root/.ollama -p 11435:11434 --name ollama ollama/ollama```

```docker exec -it ollama ollama pull exaone3.5:7.8b```

(Python 패키지):
```pip install weaviate-client

pip install transformers

pip install torch

pip install pillow

pip install rembg
```

백터값 추가 :

1. batch_indexing.py 있는 곳으로 cd 명령어써서 이동
   
2. python batch_indexing.py 명령어 실행
   IMAGE_FOLDER = r"C:\_dev5\projects_2v\script_image1\src\main\resources\static\images"
   이부분의 경로를 수정
3. yes 누르면 시작 (yes나오는 화면까지 시간 좀 걸림)
<img width="455" height="377" alt="image" src="https://github.com/user-attachments/assets/1facb759-4763-43c5-b35c-51b2be73041e" />

# 추가 사항

##JAVA(Backend)
1. config: DesktopDbJpaConfig.java
2. controller: RecommendationController.java
3. domain: converter package, desktopDb package, recommend package
4. dto: desktopDb
5. repository: desktopDb package
6. service: ai package, RecommendationFacadeService.java, RecommendationService.java
7. resource > data: passmark_cpu_id.csv, passmark_gpu_id, products_total_id

##Vue(Frontend)
1. src > components: RecommendView.vue

# 개요
해당 수정분의 프로젝트는 passmark 사이트(https://www.cpubenchmark.net/)의 독자적인 cpu, gpu 성능 점수를 기반으로 다나와 사이트의 상품의 성능 지표를 분석합니다. 사용자가 대화형 LLM에 요구 사항을 기입하면 성능 지표를 계산, 가장 적절한 성능의 상품을 추천합니다.

+ 현재 기존 코드와의 충돌 문제로 PowerShell 내에서만 테스트가 완료된 상태입니다. 코드 분리 및 피드백을 통해 웹사이트 내에서도 실행 가능하도록 수정 중에 있습니다.

