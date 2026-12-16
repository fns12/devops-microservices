// CI/CD pipeline for the Notes microservices application:
// fetch -> build -> unit test -> Docker images -> functional test ->
// Kubernetes deployment -> Prometheus/Grafana monitoring and load test -> cleanup

def SERVICES = ['frontend', 'notes-service', 'stats-service']

// Docker Hub repository name for each microservice
def imageName(String service) {
    return service == 'frontend' ? 'notes-frontend' : service
}

pipeline {
    agent any

    triggers {
        githubPush()                         // run on every push via the GitHub webhook
    }

    options {
        skipDefaultCheckout()
        buildDiscarder(logRotator(numToKeepStr: '10'))
        timeout(time: 90, unit: 'MINUTES')
    }

    parameters {
        string(name: 'CLEANUP_DELAY_MINUTES', defaultValue: '15',
               description: 'Minutes to keep the application and dashboards running before cleanup')
        booleanParam(name: 'RUN_LOAD_TEST', defaultValue: true,
                     description: 'Run the Locust workload test (about 10 minutes)')
    }

    environment {
        DOCKERHUB_USER        = 'nigehbaan12'          // Docker Hub username
        DOCKERHUB_CREDENTIALS = 'dockerhub-creds'      // Jenkins credential ID (username + access token)
        IMAGE_TAG             = "${BUILD_NUMBER}"
        STUDENT               = 'Fareena Noor (SP23-BAI-012) / Farheen Anwar (SP23-BAI-013)'
        K8S_NS                = 'notes-app'
        LOAD_STAGES           = '60:5,60:20,120:40'    // seconds:users steps for Locust
    }

    stages {

        stage('1. Code Fetch') {
            steps {
                script {
                    def scmVars = checkout scm
                    echo "Repository : ${scmVars.GIT_URL}"
                    echo "Branch     : ${scmVars.GIT_BRANCH}"
                    echo "Commit     : ${scmVars.GIT_COMMIT}"
                }
                sh '''
                    echo "===== Latest commit ====="
                    git log -1 --pretty=format:'Author : %an%nDate   : %ad%nMessage: %s'
                    echo ""
                    echo "===== Checkout status ====="
                    git status
                    ls -la
                '''
            }
        }

        stage('2. Code Build') {
            steps {
                sh 'rm -rf .venvs reports && mkdir -p reports'
                script {
                    // Docker is the build agent: each service is built inside python:3.12-slim
                    docker.image('python:3.12-slim').inside('-e HOME=/tmp') {
                        for (svc in SERVICES) {
                            sh """
                                echo "===== Building ${svc} ====="
                                python -m venv .venvs/${svc}
                                . .venvs/${svc}/bin/activate
                                pip install --quiet --disable-pip-version-check -r ${svc}/requirements.txt pytest
                                python -m compileall -q ${svc}
                                cd ${svc} && python -c "import app; print('${svc}: build OK, all dependencies resolved')"
                            """
                        }
                    }
                }
            }
        }

        stage('3. Unit Testing') {
            steps {
                script {
                    docker.image('python:3.12-slim').inside('-e HOME=/tmp') {
                        for (svc in SERVICES) {
                            sh """
                                echo "===== Unit tests: ${svc} ====="
                                . .venvs/${svc}/bin/activate
                                cd ${svc}
                                python -m pytest tests -v -p no:cacheprovider --junitxml=../reports/unit-${svc}.xml
                            """
                        }
                    }
                }
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/unit-*.xml'
                }
            }
        }

        stage('4. Docker Image Creation') {
            steps {
                script {
                    docker.withRegistry('https://index.docker.io/v1/', env.DOCKERHUB_CREDENTIALS) {
                        for (svc in SERVICES) {
                            def image = docker.build("${env.DOCKERHUB_USER}/${imageName(svc)}:${env.IMAGE_TAG}", svc)
                            image.push()                 // tag = build number
                            image.push('latest')
                        }
                    }
                }
                sh '''
                    echo "===== Images built and pushed to Docker Hub ====="
                    docker images --format "table {{.Repository}}\\t{{.Tag}}\\t{{.Size}}" | grep -E "REPOSITORY|$DOCKERHUB_USER/"
                '''
            }
        }

        stage('5. Functional Testing') {
            steps {
                sh '''
                    NET=ft-net-$BUILD_NUMBER
                    docker network create $NET

                    # Run the whole application in temporary containers
                    docker run -d --name ft-db-$BUILD_NUMBER --network $NET --network-alias postgres \
                        -e POSTGRES_DB=notesdb -e POSTGRES_USER=notes -e POSTGRES_PASSWORD=notes123 postgres:16-alpine
                    docker run -d --name ft-stats-$BUILD_NUMBER --network $NET --network-alias stats-service \
                        -e DB_HOST=postgres $DOCKERHUB_USER/stats-service:$IMAGE_TAG
                    docker run -d --name ft-notes-$BUILD_NUMBER --network $NET --network-alias notes-service \
                        -e DB_HOST=postgres -e STATS_URL=http://stats-service:5002 $DOCKERHUB_USER/notes-service:$IMAGE_TAG
                    docker run -d --name ft-frontend-$BUILD_NUMBER --network $NET \
                        -e NOTES_URL=http://notes-service:5001 -e STATS_URL=http://stats-service:5002 \
                        -e STUDENT="$STUDENT" $DOCKERHUB_USER/notes-frontend:$IMAGE_TAG

                    FRONT_IP=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' ft-frontend-$BUILD_NUMBER)
                    for i in $(seq 1 40); do
                        if curl -fs http://$FRONT_IP:5000/api/status; then echo ""; echo "All services are up"; break; fi
                        echo "Waiting for the application ($i/40)..."; sleep 3
                    done

                    # Selenium tests in their own container
                    docker build -t notes-functional-tests:$IMAGE_TAG functional-tests
                    rm -rf reports/functional && mkdir -p reports/functional
                    docker run --rm --network $NET -u $(id -u):$(id -g) \
                        -e APP_URL=http://$FRONT_IP:5000 \
                        -v "$WORKSPACE/reports/functional:/reports" \
                        notes-functional-tests:$IMAGE_TAG
                '''
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/functional/functional-report.xml'
                    archiveArtifacts artifacts: 'reports/functional/**', allowEmptyArchive: true
                    sh '''
                        docker rm -f ft-frontend-$BUILD_NUMBER ft-notes-$BUILD_NUMBER ft-stats-$BUILD_NUMBER ft-db-$BUILD_NUMBER || true
                        docker network rm ft-net-$BUILD_NUMBER || true
                    '''
                }
            }
        }

        stage('6. Kubernetes Deployment') {
            stages {
                stage('6.1 Deploy to Minikube') {
                    steps {
                        sh '''
                            kubectl cluster-info
                            # Fill in the image names, tag, version and student name
                            rm -rf rendered && mkdir rendered
                            for f in k8s/*.yaml; do
                                sed -e "s#__DOCKERHUB_USER__#$DOCKERHUB_USER#g" \
                                    -e "s#__TAG__#$IMAGE_TAG#g" \
                                    -e "s#__APP_VERSION__#1.$BUILD_NUMBER#g" \
                                    -e "s#__STUDENT__#$STUDENT#g" "$f" > rendered/$(basename "$f")
                            done
                            kubectl apply -f rendered/00-namespace-config.yaml
                            kubectl apply -f rendered/
                            for d in postgres stats-service notes-service frontend; do
                                kubectl -n $K8S_NS rollout status deployment/$d --timeout=300s
                            done
                            echo "===== Deployed resources ====="
                            kubectl -n $K8S_NS get deployments,pods,services,hpa -o wide
                            kubectl get pv
                            kubectl -n $K8S_NS get pvc
                        '''
                    }
                }

                stage('6.2 Verify Application') {
                    steps {
                        sh '''
                            URL=http://$(minikube ip):30080
                            echo "Frontend URL inside the EC2 instance: $URL"
                            curl -fs $URL/api/status; echo ""
                            curl -fs -o /dev/null -w "Add note through the frontend: HTTP %{http_code}\\n" \
                                -X POST -d "text=Deployed by Jenkins build $BUILD_NUMBER" $URL/add
                            curl -fs $URL/ | grep -o "Total notes: [0-9]*"
                        '''
                    }
                }

                stage('6.3 Fault Tolerance') {
                    steps {
                        sh '''
                            URL=http://$(minikube ip):30080
                            echo "===== Simulating the failure of a frontend pod ====="
                            kubectl -n $K8S_NS get pods -l app=frontend
                            POD=$(kubectl -n $K8S_NS get pods -l app=frontend -o jsonpath='{.items[0].metadata.name}')
                            kubectl -n $K8S_NS delete pod $POD --wait=false
                            sleep 3
                            kubectl -n $K8S_NS get pods -l app=frontend
                            kubectl -n $K8S_NS rollout status deployment/frontend --timeout=120s
                            echo "Replacement pod created:"
                            kubectl -n $K8S_NS get pods -l app=frontend
                            for i in 1 2 3 4 5; do curl -s -o /dev/null -w "Availability check $i: HTTP %{http_code}\\n" $URL/; done

                            echo "===== Simulating the failure of the database pod (data kept on the PersistentVolume) ====="
                            BEFORE=$(curl -fs $URL/ | grep -o "Total notes: [0-9]*")
                            DB_POD=$(kubectl -n $K8S_NS get pods -l app=postgres -o jsonpath='{.items[0].metadata.name}')
                            kubectl -n $K8S_NS delete pod $DB_POD
                            kubectl -n $K8S_NS rollout status deployment/postgres --timeout=180s
                            kubectl -n $K8S_NS wait --for=condition=ready pod -l app=postgres --timeout=120s
                            sleep 5
                            AFTER=$(curl -fs $URL/ | grep -o "Total notes: [0-9]*")
                            kubectl -n $K8S_NS get pods -l app=postgres
                            echo "Before database pod failure: $BEFORE"
                            echo "After recovery             : $AFTER"
                            [ "$BEFORE" = "$AFTER" ] && echo "Data survived the database pod failure"
                        '''
                    }
                }

                stage('6.4 Rolling Update') {
                    steps {
                        sh '''
                            URL=http://$(minikube ip):30080
                            echo "Current version: $(curl -fs $URL/ | grep -o 'app-version">[^<]*' | cut -d'>' -f2)"
                            # Send one request per second during the update to measure availability
                            ( while true; do
                                echo "$(date +%T) $(curl -s -o /dev/null -m 2 -w '%{http_code}' $URL/)"
                                sleep 1
                              done ) > reports/rollout-availability.log &
                            PROBE=$!
                            kubectl -n $K8S_NS set env deployment/frontend APP_VERSION=2.$BUILD_NUMBER
                            kubectl -n $K8S_NS annotate deployment/frontend kubernetes.io/change-cause="Update frontend to version 2.$BUILD_NUMBER" --overwrite
                            kubectl -n $K8S_NS rollout status deployment/frontend --timeout=180s
                            sleep 10
                            kill $PROBE
                            kubectl -n $K8S_NS rollout history deployment/frontend
                            TOTAL=$(wc -l < reports/rollout-availability.log)
                            OK=$(grep -c " 200$" reports/rollout-availability.log || true)
                            echo "Availability during the rolling update: $OK of $TOTAL requests returned HTTP 200"
                            echo "New version: $(curl -fs $URL/ | grep -o 'app-version">[^<]*' | cut -d'>' -f2)"
                        '''
                    }
                    post {
                        always {
                            archiveArtifacts artifacts: 'reports/rollout-availability.log', allowEmptyArchive: true
                        }
                    }
                }
            }
        }

        stage('7. Prometheus/Grafana Monitoring') {
            stages {
                stage('7.1 Deploy Monitoring') {
                    steps {
                        sh '''
                            kubectl apply -f monitoring/00-namespace.yaml
                            kubectl -n monitoring create configmap prometheus-config \
                                --from-file=prometheus.yml=monitoring/config/prometheus.yml --dry-run=client -o yaml | kubectl apply -f -
                            kubectl -n monitoring create configmap grafana-dashboards \
                                --from-file=notes-app-dashboard.json=monitoring/config/grafana-dashboard.json --dry-run=client -o yaml | kubectl apply -f -
                            kubectl apply -f monitoring/
                            # Restart Prometheus and Grafana so they load the latest ConfigMaps
                            kubectl -n monitoring rollout restart deployment/prometheus deployment/grafana
                            for d in kube-state-metrics prometheus grafana; do
                                kubectl -n monitoring rollout status deployment/$d --timeout=300s
                            done
                            kubectl -n monitoring get pods,services
                        '''
                    }
                }

                stage('7.2 Verify Monitoring') {
                    steps {
                        sh '''
                            NODE=$(minikube ip)
                            sleep 30   # allow the first scrapes to complete
                            echo "===== Prometheus scrape targets ====="
                            curl -fs http://$NODE:30090/api/v1/targets | python3 -c '
import json, sys
for t in json.load(sys.stdin)["data"]["activeTargets"]:
    print(t["labels"]["job"].ljust(22), t["health"].ljust(6), t["scrapeUrl"])'
                            echo "===== Grafana data source and dashboard ====="
                            curl -fs -u admin:admin123 http://$NODE:30300/api/datasources | python3 -c '
import json, sys
for d in json.load(sys.stdin): print("Data source:", d["name"], "->", d["url"])'
                            curl -fs -u admin:admin123 "http://$NODE:30300/api/search?query=Notes" | python3 -c '
import json, sys
for d in json.load(sys.stdin): print("Dashboard  :", d["title"])'

                            # Browser access from outside the EC2 instance (stopped in the Cleanup stage)
                            export JENKINS_NODE_COOKIE=dontKillMe
                            pkill -f "kubectl port-forward" || true
                            nohup kubectl -n $K8S_NS port-forward --address 0.0.0.0 service/frontend 8081:5000 > /tmp/pf-frontend.log 2>&1 &
                            nohup kubectl -n monitoring port-forward --address 0.0.0.0 service/prometheus 9090:9090 > /tmp/pf-prometheus.log 2>&1 &
                            nohup kubectl -n monitoring port-forward --address 0.0.0.0 service/grafana 3000:3000 > /tmp/pf-grafana.log 2>&1 &
                            sleep 3
                            echo "Open in a browser: app http://<EC2-IP>:8081  Prometheus http://<EC2-IP>:9090  Grafana http://<EC2-IP>:3000 (admin/admin123)"
                        '''
                    }
                }

                stage('7.3 Workload and Performance Evaluation') {
                    when {
                        expression { return params.RUN_LOAD_TEST != false }   // true on the first run too
                    }
                    steps {
                        sh '''
                            URL=http://$(minikube ip):30080
                            mkdir -p reports/load
                            docker build -t notes-load-test:$IMAGE_TAG load-tests

                            # Records replicas and HPA status every 15 seconds while a test runs
                            watch_scaling() {
                                while true; do
                                    echo "===== $(date +%T)"
                                    kubectl -n $K8S_NS get hpa --no-headers 2>/dev/null || echo "(no HPA)"
                                    kubectl -n $K8S_NS get deployment stats-service --no-headers
                                    kubectl -n $K8S_NS top pods -l app=stats-service --no-headers 2>/dev/null || true
                                    sleep 15
                                done
                            }

                            # Failed requests under overload are part of the results, so Locust must not fail the build
                            echo "===== Phase 1: increasing workload with 1 Stats Service pod and no autoscaling ====="
                            kubectl -n $K8S_NS delete hpa stats-service-hpa --ignore-not-found
                            kubectl -n $K8S_NS scale deployment/stats-service --replicas=1
                            kubectl -n $K8S_NS rollout status deployment/stats-service --timeout=120s
                            watch_scaling > reports/load/scaling-before.log 2>&1 &
                            WATCH=$!
                            docker run --rm --network host -u $(id -u):$(id -g) -e HOME=/tmp -e LOAD_STAGES="$LOAD_STAGES" \
                                -v "$WORKSPACE/reports/load:/results" notes-load-test:$IMAGE_TAG \
                                --host $URL --csv /results/before --html /results/before.html --exit-code-on-error 0
                            kill $WATCH

                            echo "===== Phase 2: the same workload with the Horizontal Pod Autoscaler enabled ====="
                            kubectl apply -f rendered/06-hpa.yaml
                            sleep 45   # let the HPA read the first CPU metrics
                            watch_scaling > reports/load/scaling-after.log 2>&1 &
                            WATCH=$!
                            docker run --rm --network host -u $(id -u):$(id -g) -e HOME=/tmp -e LOAD_STAGES="$LOAD_STAGES" \
                                -v "$WORKSPACE/reports/load:/results" notes-load-test:$IMAGE_TAG \
                                --host $URL --csv /results/after --html /results/after.html --exit-code-on-error 0
                            kill $WATCH

                            echo "===== Replica changes made by the HPA ====="
                            cat reports/load/scaling-after.log
                            kubectl -n $K8S_NS describe hpa stats-service-hpa | sed -n '/Events:/,$p'
                            echo ""
                            python3 scripts/compare_load.py reports/load/before_stats.csv reports/load/after_stats.csv \
                                reports/load/performance-comparison.txt
                        '''
                    }
                    post {
                        always {
                            archiveArtifacts artifacts: 'reports/load/**', allowEmptyArchive: true
                        }
                    }
                }
            }
        }

        stage('8. Cleanup') {
            steps {
                script {
                    def delay = (params.CLEANUP_DELAY_MINUTES ?: '15').toInteger()
                    echo "Keeping the application and monitoring running for ${delay} minutes for verification..."
                    sleep(time: delay, unit: 'MINUTES')
                }
                sh '''
                    pkill -f "kubectl port-forward" || true

                    echo "===== Removing Kubernetes application resources (Deployments, Services, HPA, PV, PVC) ====="
                    kubectl delete -f rendered/ --ignore-not-found
                    minikube ssh -- sudo rm -rf /data/notes-postgres || true

                    echo "===== Removing Prometheus and Grafana ====="
                    kubectl delete -f monitoring/ --ignore-not-found
                    kubectl delete namespace monitoring --ignore-not-found

                    echo "===== Removing Docker containers and images ====="
                    docker ps -a --filter "name=ft-" -q | xargs -r docker rm -f
                    docker images --format '{{.Repository}}:{{.Tag}}' \
                        | grep -E "notes-frontend|notes-service|stats-service|notes-functional-tests|notes-load-test" \
                        | xargs -r docker rmi -f
                    for img in notes-frontend notes-service stats-service; do
                        minikube image rm docker.io/$DOCKERHUB_USER/$img:$IMAGE_TAG || true
                    done
                    docker image prune -f

                    echo "===== Remaining resources ====="
                    kubectl get all -n $K8S_NS 2>&1 || true
                    kubectl get pv
                    docker images
                '''
            }
        }
    }

    post {
        always {
            archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true
        }
        success {
            echo 'Pipeline completed successfully.'
        }
        failure {
            echo 'Pipeline failed. Later stages were skipped; see the failed stage above.'
        }
    }
}
