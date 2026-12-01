"""Entrena y despliega el modelo en Amazon SageMaker (AWS Academy Learner Lab).

Pasos:
 1. Sube data/raw a S3.
 2. Lanza un Training Job (SKLearn container, ml.m5.large) con training/train.py.
 3. Crea el endpoint real-time `shopfast-reco-endpoint` (ml.t2.medium).
 4. Registra auto-scaling (1-2 instancias, target 70 invocaciones/instancia/min).

Uso:  python sagemaker/deploy.py --bucket shopfast-ep3-<equipo>
En AWS Academy el rol es LabRole (arn:aws:iam::<account>:role/LabRole).
"""
import argparse
import shutil
import tempfile
from pathlib import Path

import boto3
import sagemaker
from sagemaker.sklearn.estimator import SKLearn
from sagemaker.sklearn.model import SKLearnModel

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "shopfast-reco-endpoint"


def build_source_dir() -> str:
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(ROOT / "training/train.py", tmp / "train.py")
    shutil.copy(ROOT / "sagemaker/inference.py", tmp / "inference.py")
    shutil.copytree(ROOT / "src/reco_core", tmp / "reco_core")
    (tmp / "requirements.txt").write_text("pandas\nnumpy\n")
    return str(tmp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--role", default=None)
    ap.add_argument("--instance", default="ml.t2.medium")
    a = ap.parse_args()

    sess = sagemaker.Session(default_bucket=a.bucket)
    role = a.role or boto3.client("iam").get_role(RoleName="LabRole")["Role"]["Arn"]
    train_s3 = sess.upload_data(str(ROOT / "data/raw"), key_prefix="shopfast/data")
    src = build_source_dir()

    est = SKLearn(entry_point="train.py", source_dir=src, role=role, framework_version="1.2-1",
                  instance_type="ml.m5.large", instance_count=1, sagemaker_session=sess,
                  hyperparameters={"n-factors": 50, "n-epochs": 30, "lr": 0.03, "reg": 0.08,
                                   "pop-weight": 1.0, "version": "v2-hybrid"},
                  output_path=f"s3://{a.bucket}/shopfast/models")
    est.fit({"train": train_s3})

    model = SKLearnModel(model_data=est.model_data, role=role, entry_point="inference.py",
                         source_dir=src, framework_version="1.2-1", sagemaker_session=sess)
    model.deploy(initial_instance_count=1, instance_type=a.instance, endpoint_name=ENDPOINT)

    # Auto-scaling del endpoint (Application Auto Scaling)
    aas = boto3.client("application-autoscaling")
    rid = f"endpoint/{ENDPOINT}/variant/AllTraffic"
    aas.register_scalable_target(ServiceNamespace="sagemaker", ResourceId=rid,
                                 ScalableDimension="sagemaker:variant:DesiredInstanceCount",
                                 MinCapacity=1, MaxCapacity=2)
    aas.put_scaling_policy(PolicyName="shopfast-invocations-tt", ServiceNamespace="sagemaker",
                           ResourceId=rid, ScalableDimension="sagemaker:variant:DesiredInstanceCount",
                           PolicyType="TargetTrackingScaling",
                           TargetTrackingScalingPolicyConfiguration={
                               "TargetValue": 70.0,
                               "PredefinedMetricSpecification": {
                                   "PredefinedMetricType": "SageMakerVariantInvocationsPerInstance"},
                               "ScaleOutCooldown": 60, "ScaleInCooldown": 300})
    print("Endpoint listo:", ENDPOINT, "| modelo:", est.model_data)


if __name__ == "__main__":
    main()
