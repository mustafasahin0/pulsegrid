# CertificateCreateRequest

Register a hostname to track.  Only the tracking parameters live here — the observed certificate snapshot (``issuer`` / ``subject`` / ``expires_at``) and the derived ``status`` are written exclusively by ``record-check``.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**hostname** | **str** |  | 
**port** | **int** |  | [optional] [default to 443]
**warn_days_before** | **int** |  | [optional] [default to 30]

## Example

```python
from pulsegrid_sdk.models.certificate_create_request import CertificateCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of CertificateCreateRequest from a JSON string
certificate_create_request_instance = CertificateCreateRequest.from_json(json)
# print the JSON string representation of the object
print(CertificateCreateRequest.to_json())

# convert the object into a dict
certificate_create_request_dict = certificate_create_request_instance.to_dict()
# create an instance of CertificateCreateRequest from a dict
certificate_create_request_from_dict = CertificateCreateRequest.from_dict(certificate_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


