workspace "Estufa Inteligente" "Sistema IoT (simulado) de monitoramento ambiental e automacao de irrigacao em estufa." {

    model {
        operador = person "Operador da Estufa" "Acompanha o ambiente e a irrigacao e ajusta parametros." "Person"

        estufa = softwareSystem "Estufa Inteligente" "Coleta, trata e armazena dados de sensores e automatiza a irrigacao." {

            simulator = container "Simulator" "Simula sensores (ruido, deriva, lacunas, outliers) e publica leituras via MQTT." "Python" "Edge"

            mosquitto = container "Broker MQTT" "Transporte publish/subscribe das leituras (raw e clean)." "Eclipse Mosquitto" "Fog"

            preprocessor = container "Preprocessor" "Pre-processa as leituras e decide a irrigacao; grava no banco de series." "Python" "Fog" {
                subscriber = component "MQTT Subscriber" "Assina greenhouse/+/raw e desserializa as leituras (Pydantic)." "paho-mqtt"
                buffer = component "Janela Deslizante" "Mantem as ultimas N leituras por dispositivo." "collections.deque"
                pipeline = component "Pipeline de Pre-processamento" "Validacao -> Hampel -> imputacao -> filtragem." "greenhouse_common.pipeline"
                decision = component "Regra de Decisao" "Decide irrigacao com histerese sobre o dado tratado." "greenhouse_common.decision"
                writer = component "Gravador InfluxDB" "Escreve pontos raw/clean e a decisao de irrigacao." "influxdb-client"
                publisher = component "MQTT Publisher" "Republica a leitura tratada em .../clean." "paho-mqtt"
            }

            influxdb = container "Banco de Series Temporais" "Armazena leituras raw/clean e o historico de irrigacao (retencao 90 d)." "InfluxDB 2.x" "Cloud,Database"

            api = container "API REST" "Expoe as series tratadas e as decisoes de irrigacao." "Python, FastAPI" "Cloud"

            grafana = container "Dashboards" "Visualizacao em tempo real das series e da irrigacao." "Grafana" "Cloud"
        }

        # --- Relacionamentos de contexto / containers ---
        operador -> grafana "Acompanha os paineis" "HTTPS"
        operador -> api "Consulta dados" "HTTPS/JSON"

        simulator -> mosquitto "Publica leituras brutas (greenhouse/+/raw)" "MQTT"
        mosquitto -> preprocessor "Entrega leituras brutas" "MQTT"
        preprocessor -> mosquitto "Publica leituras tratadas (.../clean)" "MQTT"
        preprocessor -> influxdb "Grava raw/clean + irrigacao" "HTTP (line protocol)"
        api -> influxdb "Consulta series (Flux)" "HTTP"
        grafana -> influxdb "Consulta series (Flux)" "HTTP"

        # --- Relacionamentos entre componentes do preprocessor ---
        mosquitto -> subscriber "Entrega leitura bruta" "MQTT"
        subscriber -> buffer "Adiciona leitura"
        buffer -> pipeline "Fornece janela (DataFrame)"
        pipeline -> decision "Dado tratado"
        pipeline -> writer "Pontos raw + clean"
        decision -> writer "Decisao de irrigacao"
        writer -> influxdb "Escreve pontos" "HTTP (line protocol)"
        pipeline -> publisher "Leitura tratada"
        publisher -> mosquitto "Publica tratada (.../clean)" "MQTT"
    }

    views {
        systemContext estufa "context" "Contexto (C4 nivel 1): quem usa o sistema e com o que ele se relaciona." {
            include *
            autolayout lr
        }

        container estufa "containers" "Containers (C4 nivel 2): edge -> fog -> cloud." {
            include *
            autolayout lr
        }

        component preprocessor "components" "Componentes (C4 nivel 3) do nucleo de pre-processamento." {
            include *
            autolayout tb
        }

        dynamic preprocessor "flow" "Fluxo dinamico de uma leitura atraves do preprocessor." {
            mosquitto -> subscriber "1. Entrega leitura bruta"
            subscriber -> buffer "2. Adiciona a janela"
            buffer -> pipeline "3. Executa o pipeline"
            pipeline -> decision "4. Decide irrigacao"
            pipeline -> writer "5. Grava raw + clean"
            decision -> writer "6. Grava decisao"
            writer -> influxdb "7. Persiste no TSDB"
            pipeline -> publisher "8. Encaminha tratado"
            publisher -> mosquitto "9. Publica clean"
            autolayout tb
        }

        styles {
            element "Person" {
                shape Person
                background #08427b
                color #ffffff
            }
            element "Software System" {
                background #1168bd
                color #ffffff
            }
            element "Container" {
                background #438dd5
                color #ffffff
            }
            element "Component" {
                background #85bbf0
                color #000000
            }
            element "Edge" {
                background #2e7d32
                color #ffffff
            }
            element "Fog" {
                background #e65100
                color #ffffff
            }
            element "Cloud" {
                background #6a1b9a
                color #ffffff
            }
            element "Database" {
                shape Cylinder
            }
        }
    }
}
