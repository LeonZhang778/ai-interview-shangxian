"""AWS STS credential operations."""

from typing import Dict

import boto3

from app.core.config import settings
from app.shared.exceptions.http import APIException


def get_temporary_credentials() -> Dict:
    """
    获取AWS S3的临时访问凭证

    Returns:
        Dict: 包含临时凭证的字典，包括access key, secret key和session token
    """
    # 如果是中国区域，需要指定 endpoint_url
    region = settings.AWS_REGION
    endpoint_url = None
    if region.startswith('cn-'):
        endpoint_url = f"https://sts.{region}.amazonaws.com.cn"
    sts_client = boto3.client(
        'sts',
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=region,
        endpoint_url=endpoint_url
    )

    try:
        response = sts_client.get_session_token(
            DurationSeconds=3600  # 凭证有效期1小时
        )

        return {
            'key': response['Credentials']['AccessKeyId'],
            'secret': response['Credentials']['SecretAccessKey'],
            'token': response['Credentials']['SessionToken']
        }

    except Exception as e:
        raise APIException(
            status_code=500,
            message=f"获取临时凭证失败: {str(e)}"
        )
